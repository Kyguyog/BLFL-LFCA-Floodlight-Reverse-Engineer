#pragma once

#include <Arduino.h>
#include <lwip/inet.h>
#include <lwip/sockets.h>
#include <NimBLEDevice.h>
#include "esphome/core/component.h"

namespace esphome {
namespace brmesh_proxy {

class BRMeshProxy : public Component, public NimBLEScanCallbacks {
 public:
  void set_controller_host(const std::string &host) { this->controller_host_ = host; }
  void set_controller_port(uint16_t port) { this->controller_port_ = port; }
  void set_listen_port(uint16_t port) { this->listen_port_ = port; }
  void set_advertise_milliseconds(uint32_t milliseconds) { this->advertise_milliseconds_ = milliseconds; }

  void setup() override;
  void loop() override;
  float get_setup_priority() const override { return setup_priority::AFTER_WIFI; }
  void onResult(const NimBLEAdvertisedDevice *device) override;

 protected:
  static constexpr uint8_t MAGIC[4] = {'B', 'R', 'M', '1'};

  void receive_commands_();
  void advertise_(const uint8_t *frame);
  void forward_advertisement_(const std::string &manufacturer_data, int rssi);
  void restart_scan_();

  int udp_socket_{-1};
  sockaddr_in controller_address_{};
  NimBLEScan *scan_{nullptr};
  NimBLEAdvertising *advertising_{nullptr};
  std::string controller_host_;
  uint16_t controller_port_{18181};
  uint16_t listen_port_{18182};
  uint32_t advertise_milliseconds_{200};
  uint32_t advertise_until_{0};
  bool advertising_frame_{false};
};

}  // namespace brmesh_proxy
}  // namespace esphome
