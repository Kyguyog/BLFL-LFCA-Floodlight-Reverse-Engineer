import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.const import CONF_ID

DEPENDENCIES = ["wifi"]
AUTO_LOAD = ["esp32_ble_tracker"]

brmesh_ns = cg.esphome_ns.namespace("brmesh_proxy")
BRMeshProxy = brmesh_ns.class_("BRMeshProxy", cg.Component)

CONF_CONTROLLER_HOST = "controller_host"
CONF_CONTROLLER_PORT = "controller_port"
CONF_LISTEN_PORT = "listen_port"
CONF_ADVERTISE_MILLISECONDS = "advertise_milliseconds"

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(BRMeshProxy),
        cv.Required(CONF_CONTROLLER_HOST): cv.string,
        cv.Optional(CONF_CONTROLLER_PORT, default=18181): cv.port,
        cv.Optional(CONF_LISTEN_PORT, default=18182): cv.port,
        cv.Optional(CONF_ADVERTISE_MILLISECONDS, default=200): cv.int_range(min=100, max=5000),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    # ESPHome 2026.2+ selectively compiles Arduino libraries. NimBLEDevice.h
    # is provided by the Arduino BLE library and must be enabled explicitly.
    cg.add_library("BLE", None)
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_controller_host(config[CONF_CONTROLLER_HOST]))
    cg.add(var.set_controller_port(config[CONF_CONTROLLER_PORT]))
    cg.add(var.set_listen_port(config[CONF_LISTEN_PORT]))
    cg.add(var.set_advertise_milliseconds(config[CONF_ADVERTISE_MILLISECONDS]))
