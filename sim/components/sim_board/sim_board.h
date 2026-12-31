#pragma once

#include <string>

#include "esphome/components/gpio_expander/expander_gpio_pin.h"
#include "esphome/core/automation.h"
#include "esphome/core/component.h"

namespace esphome::sim_board {

/// Commands, one per line on UART0:
///   pin <gpio> <0|1>  level at an input pin; all are high at boot, as if pulled up
///   dial <target>     runs on_dial
///   heap              logs the free memory
class SimBoard : public Component {
 public:
  void loop() override;
  float get_setup_priority() const override { return setup_priority::BUS; }

  void pin_mode(uint8_t pin, gpio::Flags flags) {}
  bool digital_read(uint8_t pin) { return (this->levels_ >> pin) & 1; }
  void digital_write(uint8_t pin, bool value) {}

  Trigger<std::string> *get_dial_trigger() { return &this->dial_trigger_; }

 protected:
  void command_(const std::string &line);

  uint64_t levels_{~0ULL};
  std::string line_;
  Trigger<std::string> dial_trigger_;
};

using SimPin = gpio_expander::ExpanderGPIOPin<SimBoard>;

}  // namespace esphome::sim_board

ESPHOME_EXPANDER_PIN_SUMMARY_DECL(esphome::sim_board::SimBoard);
