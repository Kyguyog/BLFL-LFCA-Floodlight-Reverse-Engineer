# Changelog

## 0.9.0

- Add optional ESPHome-compatible Wi-Fi BLE proxy support.
- Continue using the local HCI adapter by default; configured proxies receive
  the same FastCon advertisements in parallel.
- Forward discovery and heartbeat advertisements from proxies back to the app
  so remote lights can be paired and controlled.

## 0.8.6

- Fix rediscovery after deleting a light. The native integration now forgets
  removed UIDs and creates the entity again when the light is paired later.

## 0.8.5

- Bundle and automatically install the native Home Assistant integration from
  the app; HACS is no longer required.
- Fix entity names so lights display as `Light 0679` instead of their internal
  device identifier.
- Handle Home Assistant's `white` light command and send the fixed-white
  payload to BLFL-LFCA floodlights.
- Use the proven short power command for plain on/off requests.
- Remove individual lights from the controller storage and Home Assistant's
  entity/device registries.
- Keep automatic pairing enabled. Already paired lights now log that they are
  skipping a redundant re-pair instead of incorrectly saying pairing is
  disabled.

## 0.6.0

- Combine RGB and fixed-white controls into each original Home Assistant light
  entity using the valid `rgb` + `white` mode pair.
- Remove the temporary separate **White LEDs** MQTT entities on upgrade.
- Preserve the last selected RGB/white mode for power and brightness changes.

## 0.5.3

- Advertise the fixed-white helper as a brightness light, because current Home
  Assistant rejects `white` as the only supported color mode.

## 0.5.2

- Treat discovered type 43169 floodlights as RGBW rather than tunable CCT.
- Use the BRmesh app's exact fixed `7f 7f` white-mode channel payload.

## 0.5.1

- Restore the proven RGB entity command behavior.
- Expose warm/cool-white LEDs as a separate color-temperature light entity,
  avoiding Home Assistant's all-zero RGBWW power-on payload.

## 0.5.0

- Expose each floodlight as an RGBWW Home Assistant light so its dedicated
  warm- and cool-white LEDs can be controlled from the existing entity.
- Preserve the selected RGB or white mode when changing brightness or power.

## 0.4.1

- Add a **Keep manually configured light** option. Disabling it removes the
  original compatibility light from persistent storage and clears its retained
  MQTT discovery record, leaving only automatically discovered lights.

## 0.4.0

- Scan automatically at startup and publish a Home Assistant **Scan for lights**
  button through MQTT discovery.
- Decode FastCon discovery broadcasts and heartbeats.
- Automatically bind lights found in their power-on pairing window, choose an
  unused address, persist their device records, and create an entity per light.
- Preserve the original configured light and migrate it into the persistent
  device list when its discovery broadcast is received.

## 0.3.4

- Remember the last RGB color and resend it with brightness-only MQTT commands,
  using the full color command format accepted by this lamp.
- Preserve the last color and brightness across off/on commands while the app
  remains running.

## 0.3.3

- Use the controller-required 100 ms minimum interval for legacy
  `ADV_NONCONN_IND` fallback advertisements.

## 0.3.2

- Pad the raw Linux HCI socket filter to its required 16-byte ABI size.

## 0.3.1

- Fall back automatically to direct legacy HCI commands when an HA OS adapter
  does not complete BlueZ's extended advertising management command.
- Preserve the proven non-connectable PDU and exact payload in the fallback
  transmitter.

## 0.3.0

- Request full hardware access so HA OS can expose the Bluetooth management
  socket required by the proven `btmgmt` transmitter.
- Make `btmgmt` the default backend. Protection mode must be disabled.

## 0.2.2

- Use a non-connectable BlueZ broadcast while retaining BlueZ-managed flags,
  matching the PDU type accepted by the floodlight.

## 0.2.1

- Let BlueZ generate the flags AD structure instead of supplying reserved AD
  type `0x01` through the generic `Data` property, which HA OS rejected while
  parsing the advertisement.

## 0.2.0

- Add a host BlueZ D-Bus advertising backend for Home Assistant OS.
- Set the required advertisement flags and 20-30 ms interval through BlueZ.
- Retain `btmgmt` as an optional backend for systems exposing raw management.

## 0.1.1

- Do not remove a nonexistent advertising instance before transmission. Some
  Home Assistant OS Bluetooth stacks never answer that management command.
- Report Bluetooth management timeouts with an adapter-specific diagnostic.

## 0.1.0

- Add Home Assistant MQTT discovery for a single BRMesh floodlight.
- Support on/off, brightness, and RGB commands.
- Transmit the physically verified 20-30 ms BLE advertisement format with
  `btmgmt`.
