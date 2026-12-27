#include "brmesh_proxy.h"

namespace esphome {
namespace brmesh_proxy {

static const char *const TAG = "brmesh_proxy";
constexpr uint8_t BRMeshProxy::MAGIC[4];

void BRMeshProxy::setup() {
  if (!this->udp_.begin(this->listen_port_)) {
    ESP_LOGE(TAG, "Could not listen on UDP port %u", this->listen_port_);
    this->mark_failed();
    return;
  }

  NimBLEDevice::init("");
  this->scan_ = NimBLEDevice::getScan();
  this->scan_->setScanCallbacks(this, true);
  this->scan_->setActiveScan(true);
  this->scan_->setInterval(45);
  this->scan_->setWindow(15);
  this->advertising_ = NimBLEDevice::getAdvertising();
  ESP_LOGI(TAG, "Ready; controller %s:%u, listen UDP %u", this->controller_host_.c_str(),
           this->controller_port_, this->listen_port_);
}

void BRMeshProxy::loop() {
  this->receive_commands_();
  if (this->advertising_frame_ && millis() >= this->advertise_until_) {
    this->advertising_->stop();
    this->advertising_frame_ = false;
    this->restart_scan_();
  }
  if (!this->advertising_frame_ && !this->scan_->isScanning()) {
    this->scan_->start(1, false);
  }
}

void BRMeshProxy::receive_commands_() {
  int packet_size = this->udp_.parsePacket();
  if (packet_size != 28) return;
  uint8_t packet[28];
  if (this->udp_.read(packet, sizeof(packet)) != sizeof(packet)) return;
  if (memcmp(packet, MAGIC, 4) != 0) return;
  this->advertise_(packet + 4);
}

void BRMeshProxy::advertise_(const uint8_t *frame) {
  if (this->scan_->isScanning()) this->scan_->stop();
  NimBLEAdvertisementData data;
  std::string manufacturer("\xf0\xff", 2);
  manufacturer.append(reinterpret_cast<const char *>(frame), 24);
  data.setManufacturerData(manufacturer);
  this->advertising_->setAdvertisementData(data);
  this->advertising_->start();
  this->advertise_until_ = millis() + this->advertise_milliseconds_;
  this->advertising_frame_ = true;
}

void BRMeshProxy::onResult(const NimBLEAdvertisedDevice *device) {
  this->forward_advertisement_(device->getManufacturerData(), device->getRSSI());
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
  this->udp_.beginPacket(this->controller_host_.c_str(), this->controller_port_);
  this->udp_.write(packet, sizeof(packet));
  this->udp_.endPacket();
}

void BRMeshProxy::restart_scan_() {
  if (!this->scan_->isScanning()) this->scan_->start(1, false);
}

}  // namespace brmesh_proxy
}  // namespace esphome
