# GoodWe Inverter for Home Assistant

Reads and controls a GoodWe inverter **without a battery** (the DT family: DT, MS, D-NS and XS) over your own network, without the cloud. [Nederlands](README.nl.md)

Developed on a GW4K-DT over Modbus TCP. The other models use the same registers but have not been tried. For an inverter with a battery, use the [integration of Home Assistant itself](https://www.home-assistant.io/integrations/goodwe/); this one refuses it.

## What it does differently

| | Home Assistant's own, and mletenay's | This one |
|---|---|---|
| After sunset | everything but the totals turns unavailable | status **Sleeping**, power 0; unavailable is kept for real problems |
| No GoodWe meter | *House consumption* repeats the production | meter sensors are left out |
| String without panels | sensors at 0 | switched off by default |
| Faults | a number | a **Fault** sensor with the reasons by name |
| Output held back | a number or text | an **Output limited** sensor with the reasons, such as overvoltage on the grid |
| Changed in the SolarGo app | seen after a restart | seen within five minutes |
| Failed command | error in the log | a clear message, and the setting is read back |
| Language | English | English and Dutch |

From mletenay's version come the export limit switch, the start and stop buttons, the polling options and the `get_parameter` and `set_parameter` actions.

## Installation

1. Give the dongle a fixed address, and make sure Home Assistant can reach it: TCP port 502, or UDP port 8899 for older dongles. On another VLAN that takes a firewall rule.
2. Add `https://github.com/mirkin-pixel/ha-goodwe-inverter` to the Marketplace (HACS before Home Assistant 2026.11) as a custom repository of type *Integration*, download it and restart. Or copy `custom_components/goodwe` to your configuration folder.
3. **Settings → Devices & services → Add integration → GoodWe**, and enter the address.

### Coming from another GoodWe integration

This one takes the same place (`goodwe`) and uses the same unique IDs, so settings, entity names and history are meant to carry over. Make a backup first.

- **From mletenay's:** remove the *download* in the Marketplace, **not** the integration under Devices & services. Install this one, then restart once.
- **From Home Assistant's own:** just install this one and restart.

Sensors this version leaves out, such as those of a missing meter, remain as "no longer provided"; you can delete them. To go back, do the same the other way around.

## Energy dashboard

Pick **Total PV Generation** as solar production. For grid consumption and return, use your smart meter.

## Own use

Under *Configure*, choose the power sensors of your smart meter, taken and returned, or a single one that turns negative when returning. You then get *Home consumption*, *Solar power used at home* and its share in percent.

## Grid voltage and problems

*Grid voltage high* turns on from 250 V on any phase, a limit you can change under *Configure*. Inverters switch off around 253 V. *Problem log* records when a fault or limitation starts and ends, with the reason and duration.

## Export limit

*Grid export limit switch* turns the limit on, *Grid export limit* sets it: in percent on three-phase models, in watts on single-phase ones.

> [!WARNING]
> What the percentage means exactly has not been verified: the GW4K-DT reads 200 with the limit off. Without a GoodWe meter the inverter cannot know what goes to the grid, so expect it to limit production instead. Try it on a sunny day and watch *Total Power* before you automate it. Settings may be stored in memory that wears out, so do not adjust it every few seconds.

## Actions

`goodwe.get_parameter` returns a setting, `goodwe.set_parameter` changes one. The latter writes straight to the inverter: a wrong value can stop or damage it.

## Troubleshooting

- **No answer:** check the address, the firewall and whether Modbus TCP is on in the dongle. At night there is no answer; after a restart in the dark the entities return in the morning.
- **SEMS app misses data:** set the interval to 30 seconds or more under *Configure*.
- **Anything else:** open an issue with the diagnostics file. Address and serial number are left out of it.

## Development

Python 3.14: `python scripts/install_test_deps.py`, then `scripts/check.sh`.

## Credits

Communication is done by the [goodwe](https://github.com/marcelblijleven/goodwe) library. Entity IDs and options follow [mletenay's integration](https://github.com/mletenay/home-assistant-goodwe-inverter). Not affiliated with GoodWe.
