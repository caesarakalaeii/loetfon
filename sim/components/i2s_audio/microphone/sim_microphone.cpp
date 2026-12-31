#include "sim_microphone.h"

#include <cmath>
#include <numbers>

#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include "esphome/core/log.h"

namespace esphome::i2s_audio {

static const char *const TAG = "sim.microphone";

static constexpr uint32_t PERIOD_MS = 16;
static constexpr size_t FRAMES = 16 * PERIOD_MS;
// 440 Hz repeats after 400 samples at 16 kHz
static constexpr size_t TABLE = 400;

void SimMicrophone::setup() {
  this->audio_stream_info_ = audio::AudioStreamInfo(32, 1, 16000);
  if (xTaskCreate(SimMicrophone::task, "sim_mic", 4096, this, 23, nullptr) != pdPASS)
    this->mark_failed();
}

void SimMicrophone::loop() {
  const auto wanted = this->listeners_ > 0 ? microphone::STATE_RUNNING : microphone::STATE_STOPPED;
  if (this->state_ != wanted) {
    this->state_ = wanted;
    ESP_LOGI(TAG, "%s", wanted == microphone::STATE_RUNNING ? "on" : "off");
  }
}

void SimMicrophone::task(void *param) {
  auto *self = static_cast<SimMicrophone *>(param);
  static int32_t table[TABLE];
  static int32_t buffer[FRAMES];
  for (size_t i = 0; i < TABLE; i++)
    table[i] = (int32_t) (0.25 * INT32_MAX * std::sin(2 * std::numbers::pi * 440 * i / 16000));
  size_t position = 0;
  TickType_t wake = xTaskGetTickCount();
  while (true) {
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(PERIOD_MS));
    if (self->state_ != microphone::STATE_RUNNING)
      continue;
    for (auto &sample : buffer) {
      sample = table[position];
      position = (position + 1) % TABLE;
    }
    self->publish_audio_({reinterpret_cast<uint8_t *>(buffer), sizeof(buffer)}, self->audio_stream_info_,
                         esp_timer_get_time() - PERIOD_MS * 1000);
  }
}

}  // namespace esphome::i2s_audio
