r"""
Native reimplementation of i3status's `volume` module.

Outputs the volume of the specified mixer on the specified device.

Configuration parameters:
    cache_timeout: refresh interval for this module; setting it also
        turns off the instant refresh on PulseAudio changes, so the
        module refreshes on this schedule only (default None)
    device: 'default' tries PulseAudio first, falling back to ALSA;
        'pulse', 'pulse:N' (sink index) or 'pulse:name' (sink name)
        force PulseAudio; anything else is used as an ALSA device name
        (default 'default')
    format: see placeholders below (default '♪: %volume')
    format_module: display format for this module (default '{output}')
    format_muted: format used when muted (default '♪: 0%%')
    mixer: ALSA mixer control name, ignored for PulseAudio
        (default 'Master')
    mixer_idx: ALSA mixer control index, ignored for PulseAudio
        (default 0)

Format placeholders:
    %volume the volume percentage, 0-100 (PulseAudio volumes can
        exceed 100%; this is clamped at 0 but not at the top end)
    %devicename the mixer element's name (ALSA) or sink description
        (PulseAudio)
    %% a literal percent sign

format_module placeholders:
    {output} the i3status module's output

Color options:
    color_degraded: muted

Type: Instance (supports multiple sections via an instance/title)

Notes:
    Talks to ALSA's mixer API directly via ctypes bindings to
    libasound, and to PulseAudio's native client API directly via
    ctypes bindings to libpulse (no subprocess, no amixer/pactl). Each
    refresh reads the sink over a fresh connection, so it's always
    current; alongside that, like i3status's pulse.c, a background
    connection subscribes to sink and server changes and refreshes the
    module the moment the volume, mute state or default sink changes,
    rather than at the next interval. It waits for a server to appear
    (and reconnects if it goes away), and isn't started for ALSA-only
    devices, or when cache_timeout is set.

    Struct layouts (pa_sink_info, pa_cvolume, pa_channel_map, etc.)
    were ported from i3status's src/pulse.c and src/print_volume.c
    against PulseAudio's stable public ABI (ctypes.CDLL has no header,
    so these are handwritten to match).

    Device dispatch matches i3status's print_volume.c:
    'pulse'/'pulse:N'/'pulse:name' always use PulseAudio with no ALSA
    fallback (an unreachable sink renders as %volume=0, unmuted,
    through the normal format). 'default' tries PulseAudio first and
    falls back to ALSA. Any other string goes straight to ALSA.

    ALSA volume mapping: logarithmic if the mixer has a usable dB range
    above 24 dB, linear otherwise (or if dB info isn't available at
    all), matching i3status's ALSA_VOLUME macro. PulseAudio volumes
    are averaged across channels via pa_cvolume_avg(), as in i3status.

@author claude

SAMPLE OUTPUT
{'full_text': '♪: 75%'}
"""

import ctypes
import math
import threading
from time import monotonic

from py3status.i3status.helpers import (
    DEFAULT_FORMAT_MODULE,
    c_atoi,
    f32,
    format_module_output,
    format_placeholders,
    resolve_cache_timeout,
)

MAX_LINEAR_DB_SCALE = 24
SND_CTL_TLV_DB_GAIN_MUTE = -9999999

PA_CHANNELS_MAX = 32
PA_CONTEXT_READY = 4
PA_CONTEXT_FAILED = 5
PA_CONTEXT_TERMINATED = 6
PA_CONTEXT_NOAUTOSPAWN = 0x0001
PA_CONTEXT_NOFAIL = 0x0002
PA_SUBSCRIPTION_MASK_SINK = 0x0001
PA_SUBSCRIPTION_MASK_SERVER = 0x0080
PA_SUBSCRIPTION_EVENT_FACILITY_MASK = 0x000F
PA_SUBSCRIPTION_EVENT_SINK = 0x0000
PA_SUBSCRIPTION_EVENT_SERVER = 0x0007
PA_SUBSCRIPTION_EVENT_TYPE_MASK = 0x0030
PA_SUBSCRIPTION_EVENT_CHANGE = 0x0010
# how often the watcher thread wakes up to check whether it should stop
WATCH_POLL_SECONDS = 0.5
# how long it waits before reconnecting after losing (or not finding) a server
WATCH_RECONNECT_SECONDS = 5.0
PA_OPERATION_RUNNING = 0
PA_VOLUME_NORM = 65536
MAX_SINK_DESCRIPTION_LEN = 128


class _PaSampleSpec(ctypes.Structure):
    _fields_ = [
        ("format", ctypes.c_int),
        ("rate", ctypes.c_uint32),
        ("channels", ctypes.c_uint8),
    ]


class _PaChannelMap(ctypes.Structure):
    _fields_ = [
        ("channels", ctypes.c_uint8),
        ("map", ctypes.c_int * PA_CHANNELS_MAX),
    ]


class _PaCVolume(ctypes.Structure):
    _fields_ = [
        ("channels", ctypes.c_uint8),
        ("values", ctypes.c_uint32 * PA_CHANNELS_MAX),
    ]


class _PaSinkPortInfo(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("description", ctypes.c_char_p),
        ("priority", ctypes.c_uint32),
        ("available", ctypes.c_int),
    ]


class _PaSinkInfo(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("index", ctypes.c_uint32),
        ("description", ctypes.c_char_p),
        ("sample_spec", _PaSampleSpec),
        ("channel_map", _PaChannelMap),
        ("owner_module", ctypes.c_uint32),
        ("volume", _PaCVolume),
        ("mute", ctypes.c_int),
        ("monitor_source", ctypes.c_uint32),
        ("monitor_source_name", ctypes.c_char_p),
        ("latency", ctypes.c_uint64),
        ("driver", ctypes.c_char_p),
        ("flags", ctypes.c_int),
        ("proplist", ctypes.c_void_p),
        ("configured_latency", ctypes.c_uint64),
        ("base_volume", ctypes.c_uint32),
        ("state", ctypes.c_int),
        ("n_volume_steps", ctypes.c_uint32),
        ("card", ctypes.c_uint32),
        ("n_ports", ctypes.c_uint32),
        ("ports", ctypes.POINTER(ctypes.POINTER(_PaSinkPortInfo))),
        ("active_port", ctypes.POINTER(_PaSinkPortInfo)),
        ("n_formats", ctypes.c_uint8),
        ("formats", ctypes.c_void_p),
    ]


_PA_SUBSCRIBE_CB = ctypes.CFUNCTYPE(
    None, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_void_p
)
_PA_SINK_INFO_CB = ctypes.CFUNCTYPE(
    None, ctypes.c_void_p, ctypes.POINTER(_PaSinkInfo), ctypes.c_int, ctypes.c_void_p
)


class _PulseWatcher(threading.Thread):
    """
    pulse.c's subscription, on a thread of its own: one long-lived context
    subscribed to sink and server events, calling `on_change` for every
    CHANGE event of either: a sink's volume, mute state or port, or the
    server's default sink. i3status wakes its main loop the same way
    (pthread_kill(main_thread, SIGUSR1)). Every poll is bounded, so stop()
    takes effect within WATCH_POLL_SECONDS.
    """

    def __init__(self, lib, on_change):
        super().__init__(name="py3status volume: PulseAudio events", daemon=True)
        self._lib = lib
        self._on_change = on_change
        self._stop_event = threading.Event()
        # keep the ctypes callback alive as long as libpulse may call it
        self._callback = _PA_SUBSCRIBE_CB(self._event)

    def stop(self):
        self._stop_event.set()
        if self.is_alive() and self is not threading.current_thread():
            self.join(timeout=WATCH_POLL_SECONDS * 4)

    def _event(self, context, event, index, userdata):
        if event & PA_SUBSCRIPTION_EVENT_TYPE_MASK != PA_SUBSCRIPTION_EVENT_CHANGE:
            return
        facility = event & PA_SUBSCRIPTION_EVENT_FACILITY_MASK
        if facility in (PA_SUBSCRIPTION_EVENT_SINK, PA_SUBSCRIPTION_EVENT_SERVER):
            self._on_change()

    def run(self):
        while not self._stop_event.is_set():
            self._watch_once()
            self._stop_event.wait(WATCH_RECONNECT_SECONDS)

    def _iterate(self, mainloop):
        """One mainloop iteration, never blocking past WATCH_POLL_SECONDS."""
        lib = self._lib
        return (
            lib.pa_mainloop_prepare(mainloop, int(WATCH_POLL_SECONDS * 1_000_000)) >= 0
            and lib.pa_mainloop_poll(mainloop) >= 0
            and lib.pa_mainloop_dispatch(mainloop) >= 0
        )

    def _watch_once(self):
        """Connect, subscribe and dispatch events until the connection or
        the module goes away."""
        lib = self._lib
        mainloop = lib.pa_mainloop_new()
        if not mainloop:
            return
        try:
            context = lib.pa_context_new(lib.pa_mainloop_get_api(mainloop), b"py3status")
            if not context:
                return
            try:
                # unlike a refresh's one-shot read, this context should wait
                # for a server to appear, as pulse.c's does
                flags = PA_CONTEXT_NOAUTOSPAWN | PA_CONTEXT_NOFAIL
                if lib.pa_context_connect(context, None, flags, None) < 0:
                    return
                subscribed = False
                while not self._stop_event.is_set():
                    state = lib.pa_context_get_state(context)
                    if state in (PA_CONTEXT_FAILED, PA_CONTEXT_TERMINATED):
                        return
                    if state == PA_CONTEXT_READY and not subscribed:
                        lib.pa_context_set_subscribe_callback(context, self._callback, None)
                        mask = PA_SUBSCRIPTION_MASK_SINK | PA_SUBSCRIPTION_MASK_SERVER
                        operation = lib.pa_context_subscribe(context, mask, None, None)
                        if not operation:
                            return
                        lib.pa_operation_unref(operation)
                        subscribed = True
                        # a server that just appeared: show it right away
                        self._on_change()
                    if not self._iterate(mainloop):
                        return
            finally:
                lib.pa_context_disconnect(context)
                lib.pa_context_unref(context)
        finally:
            lib.pa_mainloop_free(mainloop)


class Py3status:
    """ """

    # available configuration parameters
    cache_timeout = None
    device = "default"
    format = "♪: %volume"
    format_module = DEFAULT_FORMAT_MODULE
    format_muted = "♪: 0%%"
    mixer = "Master"
    mixer_idx = 0

    def post_config_hook(self):
        # an explicit cache_timeout (a py3status extra) means polling only
        polling_only = self.cache_timeout is not None
        self.cache_timeout = resolve_cache_timeout(self.py3, self.cache_timeout)

        self._lib = None
        self._alsa_error_logged = False
        self._pulse_unavailable = False
        self._pulse_lib = None
        self._force_pulse, self._sink_index, self._sink_name = self._parse_pulse_device(self.device)
        self._device_is_default = self.device.lower() == "default"
        if self._force_pulse:
            if self._sink_index is not None:
                target = f"sink index {self._sink_index}"
            elif self._sink_name:
                target = f"sink '{self._sink_name}'"
            else:
                target = "the default sink"
            self.py3.log(f"volume: device='{self.device}' -> PulseAudio only ({target})", "debug")
        elif self._device_is_default:
            self.py3.log(
                f"volume: device='{self.device}' -> PulseAudio first, ALSA fallback", "debug"
            )
        else:
            self.py3.log(f"volume: device='{self.device}' -> ALSA only", "debug")

        self._watcher = None
        if (self._force_pulse or self._device_is_default) and not polling_only:
            self._start_pulse_watcher()

    def _start_pulse_watcher(self):
        lib = self._get_pulse_lib()
        if lib is None:
            return
        self._watcher = _PulseWatcher(lib, self.py3.update)
        self._watcher.start()

    def _get_lib(self):
        if self._lib is None:
            lib = ctypes.CDLL("libasound.so.2")

            lib.snd_strerror.restype = ctypes.c_char_p
            lib.snd_strerror.argtypes = [ctypes.c_int]

            lib.snd_mixer_open.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_int]
            lib.snd_mixer_attach.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            lib.snd_mixer_selem_register.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]
            lib.snd_mixer_load.argtypes = [ctypes.c_void_p]
            lib.snd_mixer_close.argtypes = [ctypes.c_void_p]
            lib.snd_mixer_handle_events.argtypes = [ctypes.c_void_p]

            lib.snd_mixer_selem_id_malloc.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
            lib.snd_mixer_selem_id_free.argtypes = [ctypes.c_void_p]
            lib.snd_mixer_selem_id_set_index.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            lib.snd_mixer_selem_id_set_name.argtypes = [ctypes.c_void_p, ctypes.c_char_p]

            lib.snd_mixer_find_selem.restype = ctypes.c_void_p
            lib.snd_mixer_find_selem.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

            long_p = ctypes.POINTER(ctypes.c_long)
            lib.snd_mixer_selem_get_playback_dB_range.argtypes = [ctypes.c_void_p, long_p, long_p]
            lib.snd_mixer_selem_get_playback_dB.argtypes = [ctypes.c_void_p, ctypes.c_int, long_p]
            lib.snd_mixer_selem_get_capture_dB_range.argtypes = [ctypes.c_void_p, long_p, long_p]
            lib.snd_mixer_selem_get_capture_dB.argtypes = [ctypes.c_void_p, ctypes.c_int, long_p]
            lib.snd_mixer_selem_get_playback_volume_range.argtypes = [
                ctypes.c_void_p,
                long_p,
                long_p,
            ]
            lib.snd_mixer_selem_get_playback_volume.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                long_p,
            ]
            lib.snd_mixer_selem_get_capture_volume_range.argtypes = [
                ctypes.c_void_p,
                long_p,
                long_p,
            ]
            lib.snd_mixer_selem_get_capture_volume.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                long_p,
            ]

            lib.snd_mixer_selem_has_playback_switch.argtypes = [ctypes.c_void_p]
            lib.snd_mixer_selem_has_capture_switch.argtypes = [ctypes.c_void_p]
            int_p = ctypes.POINTER(ctypes.c_int)
            lib.snd_mixer_selem_get_playback_switch.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                int_p,
            ]
            lib.snd_mixer_selem_get_capture_switch.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                int_p,
            ]

            lib.snd_mixer_selem_get_name.restype = ctypes.c_char_p
            lib.snd_mixer_selem_get_name.argtypes = [ctypes.c_void_p]

            self._lib = lib
        return self._lib

    @staticmethod
    def _mixer_percent(min_v, max_v, cur_v, force_linear):
        """The 0-100 volume i3status derives from an ALSA mixer's range."""
        if force_linear or (max_v - min_v) <= MAX_LINEAR_DB_SCALE * 100:
            # single precision, like the C code's float arithmetic
            avgf = f32(f32(f32(cur_v - min_v) / f32(max_v - min_v)) * 100)
            avg = int(avgf)
            return avg if f32(avgf - avg) < 0.5 else avg + 1
        # mapped volume to be more natural for the human ear
        normalized = 10 ** ((cur_v - max_v) / 6000.0)
        if min_v != SND_CTL_TLV_DB_GAIN_MUTE:
            min_norm = 10 ** ((min_v - max_v) / 6000.0)
            normalized = (normalized - min_norm) / (1 - min_norm)
        # lround() rounds halves away from zero, round() to even
        return int(math.copysign(math.floor(abs(normalized * 100) + 0.5), normalized))

    @staticmethod
    def _pulse_volume_percent(avg):
        """The 0-100(+) volume i3status derives from a PulseAudio pa_cvolume
        average, matching roundf((float)avg_vol * 100 / PA_VOLUME_NORM):
        single-precision float arithmetic, and roundf() rounds ties away
        from zero, unlike Python's round(), which is double precision and
        rounds ties to even."""
        scaled = f32(f32(f32(avg) * 100) / PA_VOLUME_NORM)
        return int(scaled + 0.5)

    @staticmethod
    def _pulse_description(raw_bytes):
        """Decode a sink/port description, truncated the way i3status's
        fixed MAX_SINK_DESCRIPTION_LEN buffer always truncates it
        (strncpy + explicit nul), independent of its own caching
        architecture. raw_bytes is None if PulseAudio gave no description
        at all."""
        if not raw_bytes:
            return ""
        return raw_bytes[: MAX_SINK_DESCRIPTION_LEN - 1].decode(errors="replace")

    def _read_volume(self, device, mixer, mixer_idx):
        """
        Return (percent, muted, devicename), or None if the mixer couldn't
        be read at all.
        """
        lib = self._get_lib()
        capture = mixer.lower().startswith("capture")

        mixer_handle = ctypes.c_void_p()
        if lib.snd_mixer_open(ctypes.byref(mixer_handle), 0) < 0:
            return None
        try:
            if lib.snd_mixer_attach(mixer_handle, device.encode()) < 0:
                return None
            if lib.snd_mixer_selem_register(mixer_handle, None, None) < 0:
                return None
            if lib.snd_mixer_load(mixer_handle) < 0:
                return None

            sid = ctypes.c_void_p()
            lib.snd_mixer_selem_id_malloc(ctypes.byref(sid))
            try:
                lib.snd_mixer_selem_id_set_index(sid, mixer_idx)
                lib.snd_mixer_selem_id_set_name(sid, mixer.encode())
                elem = lib.snd_mixer_find_selem(mixer_handle, sid)
                if not elem:
                    return None

                lib.snd_mixer_handle_events(mixer_handle)

                force_linear = False
                min_val = ctypes.c_long()
                max_val = ctypes.c_long()
                val = ctypes.c_long()

                get_db_range = (
                    lib.snd_mixer_selem_get_capture_dB_range
                    if capture
                    else lib.snd_mixer_selem_get_playback_dB_range
                )
                get_db = (
                    lib.snd_mixer_selem_get_capture_dB
                    if capture
                    else lib.snd_mixer_selem_get_playback_dB
                )
                err = get_db_range(elem, ctypes.byref(min_val), ctypes.byref(max_val))
                if err == 0:
                    err = get_db(elem, 0, ctypes.byref(val))

                if err != 0 or min_val.value >= max_val.value:
                    get_vol_range = (
                        lib.snd_mixer_selem_get_capture_volume_range
                        if capture
                        else lib.snd_mixer_selem_get_playback_volume_range
                    )
                    get_vol = (
                        lib.snd_mixer_selem_get_capture_volume
                        if capture
                        else lib.snd_mixer_selem_get_playback_volume
                    )
                    err = get_vol_range(elem, ctypes.byref(min_val), ctypes.byref(max_val))
                    if err == 0:
                        err = get_vol(elem, 0, ctypes.byref(val))
                    force_linear = True

                if err != 0:
                    return None

                min_v, max_v, cur_v = min_val.value, max_val.value, val.value

                avg = self._mixer_percent(min_v, max_v, cur_v, force_linear)

                muted = False
                pbval = ctypes.c_int(1)
                if lib.snd_mixer_selem_has_playback_switch(elem):
                    lib.snd_mixer_selem_get_playback_switch(elem, 0, ctypes.byref(pbval))
                    muted = not pbval.value
                elif lib.snd_mixer_selem_has_capture_switch(elem):
                    lib.snd_mixer_selem_get_capture_switch(elem, 0, ctypes.byref(pbval))
                    muted = not pbval.value

                name = lib.snd_mixer_selem_get_name(elem)
                if not name:
                    # i3status takes its empty-output path here, before computing avg/mute
                    return None

                return avg, muted, name.decode(errors="replace")
            finally:
                lib.snd_mixer_selem_id_free(sid)
        finally:
            lib.snd_mixer_close(mixer_handle)

    def _get_pulse_lib(self):
        if self._pulse_unavailable:
            return None
        if self._pulse_lib is None:
            try:
                lib = ctypes.CDLL("libpulse.so.0")
            except OSError as err:
                self._pulse_unavailable = True
                # "default" still has ALSA to fall back to
                self.py3.log(
                    f"volume: PulseAudio unavailable: {err}",
                    level="warning" if self._force_pulse else "info",
                )
                return None

            lib.pa_mainloop_new.restype = ctypes.c_void_p
            lib.pa_mainloop_get_api.restype = ctypes.c_void_p
            lib.pa_mainloop_get_api.argtypes = [ctypes.c_void_p]
            lib.pa_mainloop_prepare.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.pa_mainloop_poll.argtypes = [ctypes.c_void_p]
            lib.pa_mainloop_dispatch.argtypes = [ctypes.c_void_p]
            lib.pa_mainloop_free.argtypes = [ctypes.c_void_p]

            lib.pa_context_new.restype = ctypes.c_void_p
            lib.pa_context_new.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            lib.pa_context_connect.argtypes = [
                ctypes.c_void_p,
                ctypes.c_char_p,
                ctypes.c_int,
                ctypes.c_void_p,
            ]
            lib.pa_context_get_state.restype = ctypes.c_int
            lib.pa_context_get_state.argtypes = [ctypes.c_void_p]
            lib.pa_context_disconnect.argtypes = [ctypes.c_void_p]
            lib.pa_context_unref.argtypes = [ctypes.c_void_p]

            lib.pa_context_get_sink_info_by_name.restype = ctypes.c_void_p
            lib.pa_context_get_sink_info_by_name.argtypes = [
                ctypes.c_void_p,
                ctypes.c_char_p,
                _PA_SINK_INFO_CB,
                ctypes.c_void_p,
            ]
            lib.pa_context_get_sink_info_by_index.restype = ctypes.c_void_p
            lib.pa_context_get_sink_info_by_index.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                _PA_SINK_INFO_CB,
                ctypes.c_void_p,
            ]
            lib.pa_operation_get_state.restype = ctypes.c_int
            lib.pa_operation_get_state.argtypes = [ctypes.c_void_p]
            lib.pa_operation_unref.argtypes = [ctypes.c_void_p]

            lib.pa_cvolume_avg.restype = ctypes.c_uint32
            lib.pa_cvolume_avg.argtypes = [ctypes.POINTER(_PaCVolume)]

            lib.pa_context_set_subscribe_callback.argtypes = [
                ctypes.c_void_p,
                _PA_SUBSCRIBE_CB,
                ctypes.c_void_p,
            ]
            lib.pa_context_subscribe.restype = ctypes.c_void_p
            lib.pa_context_subscribe.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]

            self._pulse_lib = lib
        return self._pulse_lib

    @staticmethod
    def _parse_pulse_device(device):
        """
        Match i3status's device dispatch (print_volume.c): returns
        (force_pulse, sink_index, sink_name). force_pulse=True means always
        use PulseAudio, with no ALSA fallback on failure. sink_index and
        sink_name are mutually exclusive; both None means "the default
        sink" (@DEFAULT_SINK@).
        """
        if not device.lower().startswith("pulse"):
            return False, None, None
        rest = device[len("pulse") :]
        if rest.startswith(":"):
            suffix = rest[1:]
            if suffix[:1].isdigit():
                # atoi(): a leading digit run is enough, trailing garbage
                # (eg "pulse:0abc") is tolerated, not an error
                return True, c_atoi(suffix), None
            return True, None, suffix
        return True, None, None

    @staticmethod
    def _pulse_iterate(lib, mainloop, deadline):
        """
        One mainloop iteration whose poll never outlives the deadline:
        pa_mainloop_iterate(block=1) has no timeout, and would wait forever
        on a server that accepts the connection but never answers. Returns
        False on timeout or mainloop error.
        """
        remaining = deadline - monotonic()
        if remaining <= 0:
            return False
        return (
            lib.pa_mainloop_prepare(mainloop, int(remaining * 1_000_000)) >= 0
            and lib.pa_mainloop_poll(mainloop) >= 0
            and lib.pa_mainloop_dispatch(mainloop) >= 0
        )

    def _read_pulse_sink(self, sink_index, sink_name, timeout=2.0):
        """
        Return (percent, muted, description) for the given PulseAudio sink
        (by index or by name, mutually exclusive; both None means the
        default sink, @DEFAULT_SINK@), or None if PulseAudio can't be
        reached or the sink can't be found.
        """
        lib = self._get_pulse_lib()
        if lib is None:
            return None

        mainloop = lib.pa_mainloop_new()
        if not mainloop:
            return None
        try:
            api = lib.pa_mainloop_get_api(mainloop)
            context = lib.pa_context_new(api, b"py3status")
            if not context:
                return None
            try:
                # no PA_CONTEXT_NOFAIL, unlike pulse.c: fail fast so "default"
                # falls back to ALSA, as i3status does while its context isn't ready
                if lib.pa_context_connect(context, None, PA_CONTEXT_NOAUTOSPAWN, None) < 0:
                    return None

                deadline = monotonic() + timeout
                state = lib.pa_context_get_state(context)
                while state not in (PA_CONTEXT_READY, PA_CONTEXT_FAILED, PA_CONTEXT_TERMINATED):
                    if not self._pulse_iterate(lib, mainloop, deadline):
                        return None
                    state = lib.pa_context_get_state(context)
                if state != PA_CONTEXT_READY:
                    return None

                result = {}

                def _callback(c, info_ptr, eol, userdata):
                    if eol or not info_ptr:
                        return
                    info = info_ptr.contents
                    avg = lib.pa_cvolume_avg(ctypes.byref(info.volume))
                    result["volume"] = self._pulse_volume_percent(avg)
                    result["muted"] = bool(info.mute)
                    # like pulse.c's store_info_from_sink_cb, an active port with
                    # no description gives an empty %devicename, not the sink's
                    if info.active_port:
                        raw = info.active_port.contents.description
                    else:
                        raw = info.description
                    result["description"] = self._pulse_description(raw)

                callback = _PA_SINK_INFO_CB(_callback)

                if sink_name is not None:
                    op = lib.pa_context_get_sink_info_by_name(
                        context, sink_name.encode(), callback, None
                    )
                elif sink_index is not None:
                    op = lib.pa_context_get_sink_info_by_index(context, sink_index, callback, None)
                else:
                    op = lib.pa_context_get_sink_info_by_name(
                        context, b"@DEFAULT_SINK@", callback, None
                    )

                if not op:
                    return None
                try:
                    deadline = monotonic() + timeout
                    op_state = lib.pa_operation_get_state(op)
                    while op_state == PA_OPERATION_RUNNING:
                        if not self._pulse_iterate(lib, mainloop, deadline):
                            break
                        op_state = lib.pa_operation_get_state(op)
                finally:
                    lib.pa_operation_unref(op)

                if "volume" not in result:
                    return None
                return result["volume"], result["muted"], result["description"]
            finally:
                lib.pa_context_disconnect(context)
                lib.pa_context_unref(context)
        finally:
            lib.pa_mainloop_free(mainloop)

    @format_module_output
    def volume(self):
        # "default" tries PulseAudio, then ALSA; "pulse[:N|:name]" never falls back
        pulse_result = None
        if self._force_pulse:
            pulse_result = self._read_pulse_sink(self._sink_index, self._sink_name)
        elif self._device_is_default:
            pulse_result = self._read_pulse_sink(None, None)

        if pulse_result is not None:
            volume, muted, devicename = pulse_result
            volume = max(volume, 0)
        elif self._force_pulse:
            # like i3status, an unreachable forced "pulse..." device renders 0%, unmuted,
            # through the normal format, unlike the ALSA failures below
            volume, muted, devicename = 0, False, ""
        else:
            try:
                alsa_result = self._read_volume(self.device, self.mixer, self.mixer_idx)
            except OSError as err:
                alsa_result = None
                if not self._alsa_error_logged:
                    self._alsa_error_logged = True
                    self.py3.log(f"volume: ALSA unavailable: {err}", level="warning")
            if alsa_result is None:
                # like i3status, a mixer open/attach/find failure outputs "", bypassing format
                return {"cached_until": self.py3.time_in(self.cache_timeout), "full_text": ""}
            volume, muted, devicename = alsa_result
            volume = max(volume, 0)

        # muted swaps in format_muted and color_degraded; the volume shown is unchanged
        selected_format = self.format_muted if muted else self.format
        color = self.py3.COLOR_DEGRADED if muted else None

        placeholders = [
            ("%%", "%"),
            ("%volume", f"{volume}%"),
            ("%devicename", devicename),
        ]
        response = {
            "cached_until": self.py3.time_in(self.cache_timeout),
            "full_text": format_placeholders(selected_format, placeholders),
        }
        if color:
            response["color"] = color
        return response

    def kill(self):
        if getattr(self, "_watcher", None):
            self._watcher.stop()


if __name__ == "__main__":
    from py3status.module_test import module_test

    module_test(Py3status)
