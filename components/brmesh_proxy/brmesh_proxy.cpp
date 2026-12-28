#include "brmesh_proxy.h"

#include <fcntl.h>
#include <cstring>

namespace esphome {
namespace brmesh_proxy {

static const char *const TAG = "brmesh_proxy";
constexpr uint8_t BRMeshProxy::MAGIC[4];

void BRMeshProxy::setup() {
  this->udp_socket_ = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  if (this->udp_socket_ < 0) {
    ESP_LOGE(TAG, "Could not create UDP socket");
    this->mark_failed();
    return;
  }
  int flags = fcntl(this->udp_socket_, F_GETFL, 0);
  fcntl(this->udp_socket_, F_SETFL, flags | O_NONBLOCK);

  sockaddr_in local_address{};
  local_address.sin_family = AF_INET;
  local_address.sin_addr.s_addr = htonl(INADDR_ANY);
  local_address.sin_port = htons(this->listen_port_);
  if (bind(this->udp_socket_, reinterpret_cast<sockaddr *>(&local_address), sizeof(local_address)) < 0) {
    ESP_LOGE(TAG, "Could not listen on UDP port %u", this->listen_port_);
    this->mark_failed();
    return;
  }
  ESP_LOGI(TAG, "UDP listener bound to port %u", this->listen_port_);
  this->controller_address_.sin_family = AF_INET;
  this->controller_address_.sin_port = htons(this->controller_port_);
  this->controller_address_.sin_addr.s_addr = inet_addr(this->controller_host_.c_str());

  if (!BLE.begin("")) {
    ESP_LOGE(TAG, "Could not initialize BLE");
    this->mark_failed();
    return;
  }
  this->scan_ = BLE.getScan();
  this->scan_.onResult([this](const BLEAdvertisedDevice &device) {
    size_t data_length = 0;
    const uint8_t *data = device.getManufacturerData(&data_length);
    if (data != nullptr && data_length != 0) {
      this->forward_advertisement_(std::string(reinterpret_cast<const char *>(data), data_length),
                                   device.getRSSI());
    }
  });
  this->scan_.setActiveScan(true);
  this->scan_.setInterval(45);
  this->scan_.setWindow(15);
  this->advertising_ = BLE.getAdvertising();
  // Match the host raw-HCI advertiser: ADV_NONCONN_IND, with the complete
  // FastCon frame in the primary advertisement and no scan response.
  this->advertising_.setType(BLEAdvType::NonConnectable);
  this->advertising_.setScanResponse(false);
  // Match the raw host advertiser's 100 ms interval on all three channels.
  this->advertising_.setInterval(100, 100);
  ESP_LOGI(TAG, "Ready; controller %s:%u, listen UDP %u", this->controller_host_.c_str(),
           this->controller_port_, this->listen_port_);
}

void BRMeshProxy::loop() {
  this->receive_commands_();
  if (this->scan_until_ != 0 && millis() >= this->scan_until_) {
    this->scan_.stop();
    this->scan_until_ = 0;
    this->radio_ready_at_ = millis() + 100;
  }
  if (this->advertising_frame_ && millis() >= this->advertise_until_) {
    this->advertising_.stop();
    this->advertising_frame_ = false;
    this->radio_ready_at_ = millis() + 100;
  }

  if (!this->pending_frame_ && this->command_queue_count_ != 0) {
    memcpy(this->pending_frame_data_, this->command_queue_[this->command_queue_head_], 24);
    this->scan_after_advertise_ = this->command_queue_scan_[this->command_queue_head_];
    this->command_queue_head_ = (this->command_queue_head_ + 1) % COMMAND_QUEUE_SIZE;
    this->command_queue_count_--;
    this->pending_frame_ = true;
  }

  // BLE scan and advertising share the controller.  Do not start one in the
  // same callback that stops the other; NimBLE can report InvalidState during
  // that transition even though isScanning()/isAdvertising() are false.
  if (this->pending_frame_) {
    // Let an active command finish its complete advertisement window. The
    // queued command is started after advertise_until_ expires below.
    if (this->advertising_frame_) {
      return;
    } else if (this->scan_.isScanning()) {
      this->scan_.stop();
      this->radio_ready_at_ = millis() + 100;
    } else if (millis() >= this->radio_ready_at_) {
      this->advertise_(this->pending_frame_data_);
      this->pending_frame_ = false;
    }
  } else if (this->scan_after_advertise_ && !this->advertising_frame_ &&
             !this->scan_.isScanning() && millis() >= this->radio_ready_at_) {
    this->scan_.start(5, false);
    this->scan_until_ = millis() + 5000;
    this->scan_after_advertise_ = false;
    ESP_LOGI(TAG, "Pairing scan started for 5 seconds");
  }
}

void BRMeshProxy::receive_commands_() {
  uint8_t packet[64];
  sockaddr_storage source{};
  socklen_t source_length = sizeof(source);
  int packet_size = recvfrom(this->udp_socket_, packet, sizeof(packet), 0,
                             reinterpret_cast<sockaddr *>(&source), &source_length);
  if (packet_size < 0) return;
  ESP_LOGI(TAG, "Received UDP packet (%d bytes)", packet_size);
  bool pairing_scan = packet_size == 29 && packet[4] == 'S';
  if (packet_size != 28 && !pairing_scan) {
    ESP_LOGW(TAG, "Ignoring UDP packet with unexpected size: %d", packet_size);
    return;
  }
  if (memcmp(packet, MAGIC, 4) != 0) {
    ESP_LOGW(TAG, "Ignoring UDP packet with invalid BRM1 header");
    return;
  }
  ESP_LOGI(TAG, "Received BRMesh command; advertising it over BLE");
  this->start_advertising_(packet + (pairing_scan ? 5 : 4), pairing_scan);
}

void BRMeshProxy::start_advertising_(const uint8_t *frame, bool pairing_scan) {
  if (this->have_last_received_frame_ &&
      memcmp(this->last_received_frame_, frame, sizeof(this->last_received_frame_)) == 0 &&
      millis() - this->last_received_at_ < 2000) {
    ESP_LOGD(TAG, "Ignoring duplicate BLE command retransmission");
    return;
  }
  if (this->command_queue_count_ >= COMMAND_QUEUE_SIZE) {
    ESP_LOGW(TAG, "Command queue full; dropping BLE command");
    return;
  }
  memcpy(this->last_received_frame_, frame, sizeof(this->last_received_frame_));
  this->last_received_at_ = millis();
  this->have_last_received_frame_ = true;
  memcpy(this->command_queue_[this->command_queue_tail_], frame, 24);
  this->command_queue_scan_[this->command_queue_tail_] = pairing_scan;
  this->command_queue_tail_ = (this->command_queue_tail_ + 1) % COMMAND_QUEUE_SIZE;
  this->command_queue_count_++;
  if (this->scan_.isScanning() || this->advertising_frame_)
    this->radio_ready_at_ = millis() + 100;
}

void BRMeshProxy::advertise_(const uint8_t *frame) {
  BLEAdvertisementData data;
  // Feed NimBLE the exact 31-byte legacy payload used by the host raw-HCI
  // advertiser: 02 01 02 1b ff f0 ff followed by the FastCon frame.
  uint8_t raw_data[31] = {0x02, 0x01, 0x02, 0x1b, 0xff, 0xf0, 0xff};
  memcpy(raw_data + 7, frame, 24);
  data.addRaw(raw_data, sizeof(raw_data));
  this->advertising_.setAdvertisementData(data);
  BTStatus status = this->advertising_.start(this->advertise_milliseconds_);
  if (!status) {
    ESP_LOGE(TAG, "BLE advertisement rejected: %s", status.toString());
    this->advertising_frame_ = false;
    this->radio_ready_at_ = millis() + 250;
    return;
  }
  ESP_LOGI(TAG, "BLE advertisement started for %u ms", this->advertise_milliseconds_);
  this->advertise_until_ = millis() + this->advertise_milliseconds_;
  this->advertising_frame_ = true;
}

void BRMeshProxy::forward_advertisement_(const std::string &manufacturer_data, int rssi) {
  if (manufacturer_data.size() < 24) return;
  const char *payload = manufacturer_data.data();
  if (manufacturer_data.size() >= 26 &&
      static_cast<uint8_t>(payload[0]) == 0xf0 && static_cast<uint8_t>(payload[1]) == 0xff) {
    payload += 2;
  }
  if (manufacturer_data.size() < static_cast<size_t>(payload - manufacturer_data.data()) + 24) return;

  uint8_t packet[30];
  memcpy(packet, MAGIC, 4);
  packet[4] = 'A';
  packet[5] = static_cast<uint8_t>(constrain(rssi, -127, 0));
  memcpy(packet + 6, payload, 24);
  int sent = sendto(this->udp_socket_, packet, sizeof(packet), 0,
         reinterpret_cast<const sockaddr *>(&this->controller_address_),
         sizeof(this->controller_address_));
  ESP_LOGI(TAG, "Forwarded BLE advertisement to controller (%d bytes, RSSI %d)", sent, rssi);
}

void BRMeshProxy::restart_scan_() {
  // Scanning is intentionally explicit: only a packet generated by the HA
  // Scan button sets scan_after_advertise_.
}

}  // namespace brmesh_proxy
}  // namespace esphome
