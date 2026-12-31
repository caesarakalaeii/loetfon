import esphome.codegen as cg
from esphome.components import audio, microphone
import esphome.config_validation as cv
from esphome.const import CONF_ID

from .. import CONF_I2S_AUDIO_ID, I2SAudioComponent, i2s_audio_ns

DEPENDENCIES = ["i2s_audio"]

SimMicrophone = i2s_audio_ns.class_("SimMicrophone", microphone.Microphone, cg.Component)


def _set_stream_limits(config):
    audio.set_stream_limits(
        min_bits_per_sample=32,
        max_bits_per_sample=32,
        min_channels=1,
        max_channels=1,
        min_sample_rate=16000,
        max_sample_rate=16000,
    )(config)
    return config


# What this microphone delivers is fixed, so anything else in the YAML is an error.
CONFIG_SCHEMA = cv.All(
    microphone.MICROPHONE_SCHEMA.extend(
        {
            cv.GenerateID(): cv.declare_id(SimMicrophone),
            cv.GenerateID(CONF_I2S_AUDIO_ID): cv.use_id(I2SAudioComponent),
            cv.Required("sample_rate"): cv.one_of(16000, int=True),
            cv.Required("bits_per_sample"): cv.All(
                cv.float_with_unit("bits", "bit"), cv.one_of(32, int=True)
            ),
            cv.Optional("num_channels", default=1): cv.one_of(1, int=True),
        }
    )
    .extend(cv.COMPONENT_SCHEMA)
    .extend({}, extra=cv.ALLOW_EXTRA),
    _set_stream_limits,
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await microphone.register_microphone(var, config)
