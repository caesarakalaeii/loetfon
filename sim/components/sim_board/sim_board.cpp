#include "sim_board.h"

#include <cstdio>

#include <driver/uart.h>
#include <esp_heap_caps.h>

#include "esphome/core/log.h"

ESPHOME_EXPANDER_PIN_SUMMARY(esphome::sim_board::SimBoard, "GPIO%u (simulated)")

namespace esphome::sim_board {

static const char *const TAG = "sim.board";

void SimBoard::loop() {
  // The logger has installed the driver for UART0.
  char c;
  while (uart_read_bytes(UART_NUM_0, &c, 1, 0) == 1) {
    if (c == '\n') {
      this->command_(this->line_);
      this->line_.clear();
    } else if (c != '\r' && this->line_.size() < 100) {
      this->line_ += c;
    }
  }
}

void SimBoard::command_(const std::string &line) {
  unsigned pin, level;
  if (sscanf(line.c_str(), "pin %u %u", &pin, &level) == 2 && pin < 64) {
    const uint64_t bit = 1ULL << pin;
    this->levels_ = level ? this->levels_ | bit : this->levels_ & ~bit;
  } else if (line.rfind("dial ", 0) == 0) {
    this->dial_trigger_.trigger(line.substr(5));
  } else if (line == "heap") {
    ESP_LOGI(TAG, "heap: internal=%u psram=%u", (unsigned) heap_caps_get_free_size(MALLOC_CAP_INTERNAL),
             (unsigned) heap_caps_get_free_size(MALLOC_CAP_SPIRAM));
  } else if (!line.empty()) {
    ESP_LOGW(TAG, "unknown command: %s", line.c_str());
  }
}

}  // namespace esphome::sim_board
