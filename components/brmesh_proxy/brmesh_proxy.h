#pragma once

#include <Arduino.h>
#include <lwip/inet.h>
#include <lwip/sockets.h>
#include <BLE.h>
#include "esphome/core/component.h"

namespace esphome {
namespace brmesh_proxy {

class BRMeshProxy : public Component {
 public:
  void set_controller_host(const std::string &host) { this->controller_host_ = host; }
  void set_controller_port(uint16_t port) { this->controller_port_ = port; }
  void set_listen_port(uint16_t port) { this->listen_port_ = port; }
  void set_advertise_milliseconds(uint32_t milliseconds) { this->advertise_milliseconds_ = milliseconds; }

  void setup() override;
  void loop() override;
  float get_setup_priority() const override { return setup_priority::AFTER_WIFI; }

 protected:
  static constexpr uint8_t MAGIC[4] = {'B', 'R', 'M', '1'};

  void receive_commands_();
  void advertise_(const uint8_t *frame);
  void start_advertising_(const uint8_t *frame, bool pairing_scan = false);
  void forward_advertisement_(const std::string &manufacturer_data, int rssi);
  void restart_scan_();

  int udp_socket_{-1};
  sockaddr_in controller_address_{};
  BLEScan scan_;
  BLEAdvertising advertising_;
  std::string controller_host_;
  uint16_t controller_port_{18181};
  uint16_t listen_port_{18182};
  uint32_t advertise_milliseconds_{200};
  uint32_t advertise_until_{0};
  uint32_t radio_ready_at_{0};
  uint32_t scan_until_{0};
  bool advertising_frame_{false};
  bool pending_frame_{false};
  bool scan_after_advertise_{false};
  uint8_t pending_frame_data_[24]{};
  static constexpr uint8_t COMMAND_QUEUE_SIZE = 16;
  uint8_t command_queue_[COMMAND_QUEUE_SIZE][24]{};
  bool command_queue_scan_[COMMAND_QUEUE_SIZE]{};
  uint8_t command_queue_head_{0};
  uint8_t command_queue_tail_{0};
  uint8_t command_queue_count_{0};
  uint8_t last_received_frame_[24]{};
  uint32_t last_received_at_{0};
  bool have_last_received_frame_{false};
};

}  // namespace brmesh_proxy
}  // namespace esphome
