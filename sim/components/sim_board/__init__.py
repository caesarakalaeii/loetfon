"""The parts of the board that a test touches from outside, driven over the serial console."""

from esphome import automation, pins
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.const import CONF_ID, CONF_NUMBER

AUTO_LOAD = ["gpio_expander"]
DEPENDENCIES = ["esp32", "logger"]

CONF_SIM_BOARD = "sim_board"
CONF_ON_DIAL = "on_dial"

sim_board_ns = cg.esphome_ns.namespace("sim_board")
SimBoard = sim_board_ns.class_("SimBoard", cg.Component)
SimPin = sim_board_ns.class_("SimPin", cg.GPIOPin, cg.Parented.template(SimBoard))

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(SimBoard),
        cv.Optional(CONF_ON_DIAL): automation.validate_automation(single=True),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    # ESPHome's ethernet accepts OPENETH on the S3, but its header needs these two
    # names from the driver of a network controller that the S3 does not have.
    cg.add_build_flag("-Demac_rmii_clock_mode_t=int")
    cg.add_build_flag("-DEMAC_CLK_EXT_IN=0")
    if CONF_ON_DIAL in config:
        await automation.build_automation(
            var.get_dial_trigger(), [(cg.std_string, "target")], config[CONF_ON_DIAL]
        )


def _pin_number(value):
    """Takes the number as it is written for the real chip, for example GPIO47."""
    if isinstance(value, str) and value.upper().startswith("GPIO"):
        value = value[4:]
    return cv.int_range(min=0, max=48)(value)


PIN_SCHEMA = pins.gpio_base_schema(SimPin, _pin_number, invertible=True).extend(
    {
        cv.Required(CONF_SIM_BOARD): cv.use_id(SimBoard),
        cv.Optional("ignore_strapping_warning"): cv.boolean,
    }
)


@pins.PIN_SCHEMA_REGISTRY.register(CONF_SIM_BOARD, PIN_SCHEMA)
async def sim_pin_to_code(config):
    return await pins.new_parented_pin(config, CONF_SIM_BOARD)
