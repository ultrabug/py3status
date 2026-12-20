# Developing and Contributing

Contributions to py3status including documentation, the core code, or
for new or existing modules are very welcome.

- Please read the [Zen of py3status](#zen-of-py3status), the few things
  to keep in mind when contributing or taking part in this project.
- Feel free to open a [GitHub issue](https://github.com/ultrabug/py3status/issues)
  to propose your ideas as a request for comments **`[RFC]`**, and to join
  us on [IRC](index.md#live-irc-chat) for a live chat.
- To make a contribution, please open a
  [GitHub pull request](https://github.com/ultrabug/py3status/pulls).
  Any functional change goes through a pull request, even from people
  with push access.
- Each pull request needs at least one approval from a project
  maintainer before it can be merged.

## Zen of py3status

1. **Efficient and simple defaults.**
   We like py3status because it's a drop-in replacement for i3status. i3
   users don't expect fancy and magical things; they use i3 because it's
   simple and efficient. Keep configuration options and default formats
   as simple as possible.

2. **Just because you can doesn't mean you should.**
   In modules, expose things that you *will* use, not things that you
   *could* use. In core, make features and options as seamless as
   possible (lazy loading), with sane defaults and no mandatory
   requirements.

3. **Good enough is good enough.**
   Strive for and accept "good enough" features and proposals. Refrain
   from refining indefinitely.

4. **One feature or idea at a time.**
   Trust and foster iteration with your peers by avoiding digressions.
   Keep discussions focused on the initial topic and easy to get into.
   Proposals should not contain multiple features or corrections at once.

5. **Modules are responsible for user information and interactions.**
   That is, what's written in the bar and how it behaves on clicks.

6. **Core is responsible for user experience.**
   Core features and configuration options should focus on user
   experience. Things related to the general output of the bar are
   handled by core. Smart things layered over modules, such as
   standardized options, also belong in core.

7. **Rely on the i3status color scheme.**
   No fancy colors by default, only i3status good, degraded and bad. If
   we want to provide enhanced coloring, it should be through a core
   feature such as thresholds.

8. **Rely on the i3bar protocol.**
   Whatever it makes possible, we should support and offer.

## What you will need

- `python` <https://www.python.org>
- `i3status` <https://i3wm.org/i3status>
- `hatch` <https://hatch.pypa.io>

`hatch` manages everything else (pytest, ruff, black, isort, the docs
toolchain) as isolated environments - you don't need to install those
individually.

## Setting up a development environment

```bash
# First, clone the git repository using https or ssh
$ git clone https://github.com/ultrabug/py3status.git  # https
$ git clone git@github.com:ultrabug/py3status.git  # ssh (needs github account)

# cd to the py3status directory
$ cd py3status

# install it in editable mode
$ pip install -e .
```

You can now run py3status, and any change you make to the code is used
the next time it starts.

## Documentation

Documentation pages are located under the docs/ folder.

To run the documentation site locally (useful for previewing changes), use:
```bash
$ hatch run docs:serve
```

## Testing with hatch

py3status uses hatch for testing. All submissions to the project must pass
testing.

Run the test suite:
```bash
$ hatch run test:test
```

Run style checks (ruff, black, isort):
```bash
$ hatch run style:check
```

Or run both at once:
```bash
$ hatch run all
```

Tests are kept in the `tests` directory.

## Github Actions

When you create your Pull Request, checks from the Github Actions CI will
automatically run.

If something fails in the CI:

- Take a look the build log
- If you don't get what is failing or why it is failing, feel free to
  tell it as a comment in your PR: people here are helpful and
  open-minded :)
- Once the problem is identified and fixed, rebase your commit with
  the fix and push it on your fork to trigger the CI again

## Running i3status in a container

Some distributions give i3status the `CAP_NET_ADMIN` capability, which it
needs for some network details such as link speed. Containers often
don't allow it, so i3status fails to start there.

Check whether i3status has the capability:
```bash
$ getcap "$(command -v i3status)"
/usr/sbin/i3status = cap_net_admin+ep
```

If you don't need those details, remove the capability:
```bash
$ sudo setcap -r "$(command -v i3status)"
```

## Profiling py3status

To check whether a change makes py3status faster or slower, use
[py3status-profiler](https://github.com/tobes/py3status-profiler). It
runs py3status for a set time under a profiler and reports the CPU time
used, so you can compare two versions or branches. Sample output, from
10-minute runs under each profiler it supports:
```text
# pprofile
Running tests for 10 minutes.
[██████████] 100.00%  10:00  (22.12)
user 21.41s
system 0.71s
total 22.12s

# vmprof
Running tests for 10 minutes.
[██████████] 100.00%  10:00  (2.10)
user 1.77s
system 0.33s
total 2.1s

# cprofile
Running tests for 10 minutes.
[██████████] 100.00%  10:00  (0.92)
user 0.87s
system 0.05s
total 0.92
```

Compare `total` between runs with the same profiler; the profilers add
very different overhead, so their totals can't be compared with each
other.
