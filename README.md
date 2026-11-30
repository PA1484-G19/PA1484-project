# PA1484 – Live departures for stops in Karlskrona

## Introduction
This project is for showing live departures for stops in Karlskrona, and is for users who need this live departues for stops in Karlskrona. It does this through a ESP32-T4-S3 LilyGO touchscreen using the PlatformIO framework and Micropython. The user can interactively select on the touchscreen in the settings which stop they want to see the departures for, and the system then will show departures for that stop in the departure screen.

## Getting started
### Prerequisites
To develop for the project, the following programs are recommended to be installed:
- [platformio](https://platformio.org/): for code deployment
- [ruff](https://github.com/astral-sh/ruff): for formatting and linting
- [ty](https://github.com/astral-sh/ty): for type checking
- [typos](https://github.com/crate-ci/typos): for spell checking

### Make actions
The Makefile is not used for builds/deployment, only for running checks/formatting, mainly:
- `make check`: type checking (requires [ty](https://github.com/astral-sh/ty))
- `make format`/`make check-format`: formatting (requires [ruff](https://github.com/astral-sh/ruff))
- `make lint`/`make lint-fix`: linting (requires [ruff](https://github.com/astral-sh/ruff))

### Merging to main branch
One should make sure that the commit merged to the main branch passes all GitHub workflows, by creating a GitHub PR (which will then run the GitHub workflows).
One should always test that the code works on a device. If one can not do such a test, then the PR one creates should have the label `To test`. The PR should not be merged until that label is removed. If one comes across a `To test` label and one has access device, then test the code on that device and, given it works and does not change things outside the PR's range, remove the `To test` label from the PR.

### GitHub Workflows
GitHub workflows run on PR, and do the following:
- Type checking: runs `make check`
- Linting: runs `make lint`
- Format checking: runs `make check-format`
- Syntax checking: makes sure that all .py files have valid Micropython syntax
- Spell checking: looks for typos using [typos](https://github.com/crate-ci/typos)

## Building and running
### Prerequisites
Make sure that [platformio](https://platformio.org/) is installed.
Have a trafiklab realtime-api key, which requires agreeing to [trafiklab's terms](https://developer.trafiklab.se/terms).

### (Linux only) serial port access
<!--This section was copied from the old README-->
On Linux the board's serial port is owned by a system group, so PlatformIO cannot open it until you grant access.
Install the PlatformIO udev rules once:

```bash
curl -fsSL https://raw.githubusercontent.com/platformio/platformio-core/develop/platformio/assets/system/99-platformio-udev.rules \
  | sudo tee /etc/udev/rules.d/99-platformio-udev.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Then unplug and reconnect the board. If the port is still unreadable, add
yourself to the group that owns it (`ls -l /dev/ttyACM0` shows which):
`dialout` on Debian/Ubuntu, `uucp` on Arch.

```bash
sudo usermod -aG dialout $USER   # or uucp
```

Log out and back in for the group change to take effect.

### Files to create
Create the `project/secrets.py` file with the following content (replace `{}` with own content):
```python
WIFI_SSID      = "{wifi SSID}"
WIFI_PASSWORD  = "{wifi password}"
API_KEY        = "{trafiklab realtime-api key}"
```

### Code deploying
1. Plug in the device
2. On the device, enter upload mode by: hold **BOOT**, tap **RESET**, release **BOOT** <!--This is basically always required (most of the time the device will already have something running), so might as well have it as part of the main steps instead of having it in the Troubleshooting section-->
3. Run `pio run --target upload`
4. Reset the device (by pressing the **RESET** button)

#### Troubleshooting: xtensa-esp32s3-elf-gcc: command not found
Run `pio pkg install --no-save -t toolchain-xtensa-esp32s3@8.4.0+2021r2-patch5`
<!--This problem always happens on first deploy, should probably add the package as a dependency to platformio.ini-->

### After deployment
After deployment make sure that the device can connect to the wifi, and that the live data fetching works. Wifi not working will cause some of the features to not work (and thus is seen as undefined behaviour).

## Features
- [x] US1.1: As a user, I want to see a starting screen displaying the project name, current program version, group number, and members' names.
- [x] US1.2B: As a user, I want to see the departure screen showing departure data: departure time, line, destination, and departure status for any destinations in Karlskrona using live data from Trafiklab (https://www.trafiklab.se/sv/api/our-apis/trafiklab-realtime-apis/).
- [x] US2.1: As a user, I want to navigate between different screens by sliding a finger over the touchscreen.
- [x] US3.1: As a user, I want to access a settings screen.
- [x] US3.2C: As a user, I want to search and select different stops for US1.2B.
- [x] US3.3: As a user, I want to select a transport type (bus, train, ferry, and all) using a dropdown.
- [x] US3.4: As a user, I want to save my current settings as the default and have them restored when the device restarts.
- [x] US3.5: As a user, I want to reset my current settings to the stored default settings.
- [x] US4.1: As a user, I want the live departure data to update automatically in 60 seconds.
- [x] US4.2B: As a user, I want to manually refresh the departure data with a button in the settings screen.
- [x] US4.3: As a user, I want to see the current Wi-Fi connection and live data status on the settings screen.
- [ ] US5.1: As a user, I want to access a journey selection screen.
- [ ] US5.2B: As a user, I want to search for and select a starting stop and a final destination stop for
US5.3.
- [ ] US5.3B: As a user, I want to see the top matching journey, based on arrival time to the final destination, that shows the departure time for each intermediate stop where I must change transportation.
