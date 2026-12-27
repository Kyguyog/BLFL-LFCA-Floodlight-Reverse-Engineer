# BRMesh Floodlight Controller

This app controls and pairs BLFL-LFCA/BroadLink FastCon lights through the
Bluetooth adapter attached to the Home Assistant OS machine. It creates normal
Home Assistant light entities through the native `brmesh` custom integration.

Each discovered RGBW floodlight is exposed as one entity with **Color** and
**White** modes. Color controls the RGB LEDs; White switches to the dedicated
fixed-white LEDs. Brightness and power retain the most recently selected mode.

## Before installing

The app automatically installs its bundled `brmesh` integration into Home
Assistant's `/config/custom_components` directory. After the app starts for the
first time, restart Home Assistant once, then add **BRMesh Floodlights** from
the Integrations page and enter the app URL (port 8099 by default). HACS is not
required. Configure an API token in the app and in the integration if the API
is not kept on a trusted local network.

The Home Assistant machine must have a local Bluetooth adapter that supports
BLE advertising. An ESPHome Bluetooth proxy cannot transmit these proprietary
BRMesh control advertisements for this app.

## Configuration

- `adapter_index`: Linux Bluetooth adapter number; `0` means `hci0`.
- The controller always uses the raw legacy HCI transmitter for compatible
  FastCon packets. Protection mode must be disabled.
- `advertise_seconds`: How long each command is repeated. The default is `0.2`
  seconds; increase it if a particular light needs a longer transmission.
- `api_port`: Local HTTP port used by the native integration.
- `api_token`: Optional bearer token required by the native integration.
- `proxy_addresses`: Optional comma-separated `HOST:PORT` addresses of
  ESPHome BRMesh proxies. The local HCI adapter remains enabled and is used by
  default; configured proxies receive the same advertisements in parallel.
- `proxy_listen_port`: UDP port on which the app receives BLE advertisements
  forwarded by proxies (default `18181`).

The ESPHome proxy component is available directly from this GitHub repository
through `external_components`; no local component copying is required.

Save the options, start the app, and inspect its Log tab. The new light should
appear under the **BRMesh Floodlights** integration.

## Discovering and pairing lights

The app generates a random mesh key on first start and stores it in
`/data/mesh_key`; it reuses that key after restarts. The app does not scan at
startup. Use the **Scan for lights** button under the BRMesh Controller device
when you are ready to pair. A light only answers during its short
power-on pairing window:

1. Switch the light off at the wall.
2. Press **Scan for lights** in Home Assistant.
3. Switch the light on during the scan burst.

The app saves the device ID, device type, device key, and assigned mesh address
under `/data/devices.json`, sends the FastCon bind command, and publishes the
new light entity. A heartbeat from the assigned
address is logged as pairing confirmation. The saved list survives app updates
and restarts.

## Protection mode

This app requires **Protection mode to be disabled** on its Info page. The
FastCon lamp requires an exact raw Bluetooth management advertisement that the
host BlueZ D-Bus API cannot reproduce. The app therefore requests full hardware
access and the `NET_ADMIN`/`NET_RAW` capabilities. Only install it from source
you trust.

## Limitations

The lamp does not report its state, so the entity is optimistic: Home Assistant
shows the last command it sent. On/off, brightness, and RGB are supported.
Device-side clock/timer/schedule commands are not included because their packet
format has not yet been captured and verified to execute without a phone or
Home Assistant present.
