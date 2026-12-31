"""Stands in for ESPHome's i2s_audio in QEMU, which has no I2S.

It has the same name on purpose: the phone's YAML stays as it is, and voip_stack
only uses the output feedback of a speaker whose platform is called i2s_audio.
"""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.const import CONF_ID

DEPENDENCIES = ["esp32"]
MULTI_CONF = True

i2s_audio_ns = cg.esphome_ns.namespace("i2s_audio")
I2SAudioComponent = i2s_audio_ns.class_("I2SAudioComponent", cg.Component)

CONF_I2S_AUDIO_ID = "i2s_audio_id"

# Pins and other wiring are accepted and ignored.
CONFIG_SCHEMA = cv.Schema(
    {cv.GenerateID(): cv.declare_id(I2SAudioComponent)}, extra=cv.ALLOW_EXTRA
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
