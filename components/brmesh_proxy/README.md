# BRMesh ESPHome proxy component

This external ESPHome component adds a Wi-Fi/BLE proxy for the BRMesh Floodlight
Controller. It uses UDP only for the private controller-to-proxy link; it does
not use MQTT.

The HA app sends FastCon advertisements to the proxy and the proxy forwards
discovered BLE advertisements back to the app. The local HCI adapter remains
enabled and is always used as the default path.

Example:

```yaml
esp32:
  board: esp32-c3-devkitm-1
  framework:
    type: arduino
    sdkconfig_options:
      CONFIG_BT_ENABLED: y
      CONFIG_BT_NIMBLE_ENABLED: y
      CONFIG_BT_BLUEDROID_ENABLED: n
      CONFIG_BT_CONTROLLER_ENABLED: y
      CONFIG_BTDM_CTRL_MODE_BLE_ONLY: y
      CONFIG_BTDM_CTRL_MODE_BR_EDR_ONLY: n
      CONFIG_BTDM_CTRL_MODE_BTDM: n
      CONFIG_BT_NIMBLE_ROLE_OBSERVER: y
      CONFIG_BT_NIMBLE_ROLE_BROADCASTER: y

# Do not add esp32_ble_tracker or bluetooth_proxy. The custom component owns
# the BLE scanner and advertiser.

external_components:
  - source:
      type: git
      url: https://github.com/Kyguyog/BLFL-LFCA-Floodlight-Reverse-Engineer
      ref: main
    components: [brmesh_proxy]

brmesh_proxy:
  controller_host: 192.168.1.10
  controller_port: 18181
  listen_port: 18182
  advertise_milliseconds: 200
```

Configure the HA app's `proxy_addresses` as the proxy's address, for example
`192.168.1.50:18182`. The proxy and HA host must be able to exchange UDP
traffic on the configured ports.
