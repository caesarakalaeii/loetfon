#include "sim_speaker.h"

#include <cstring>

#include <driver/uart.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include "esphome/core/log.h"

namespace esphome::i2s_audio {

static const char *const TAG = "sim.speaker";

static constexpr uint32_t PERIOD_MS = 10;
static constexpr size_t FRAMES = 16 * PERIOD_MS;
static constexpr size_t BUFFER_BYTES = 16000 * 2 / 2;  // 500 ms, the default of the real driver
static constexpr uint32_t TIMEOUT_MS = 500;            // also the default

void SimSpeaker::setup() {
  uart_config_t config{};
  config.baud_rate = 2000000;
  config.data_bits = UART_DATA_8_BITS;
  config.parity = UART_PARITY_DISABLE;
  config.stop_bits = UART_STOP_BITS_1;
  config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
  config.source_clk = UART_SCLK_DEFAULT;
  this->buffer_ = ring_buffer::RingBuffer::create(BUFFER_BYTES);
  if (this->buffer_ == nullptr || uart_param_config(UART_NUM_1, &config) != ESP_OK ||
      uart_driver_install(UART_NUM_1, 256, 8192, 0, nullptr, 0) != ESP_OK ||
      xTaskCreate(SimSpeaker::task, "sim_speaker", 4096, this, 19, nullptr) != pdPASS)
    this->mark_failed();
}

void SimSpeaker::loop() {
  if (this->wanted_ && this->state_ == speaker::STATE_STOPPED) {
    this->buffer_->reset();
    this->underruns_ = 0;
    this->state_ = speaker::STATE_RUNNING;
    ESP_LOGI(TAG, "on");
  } else if (!this->wanted_ && this->state_ == speaker::STATE_RUNNING) {
    this->state_ = speaker::STATE_STOPPED;
    ESP_LOGI(TAG, "off, underruns=%u", (unsigned) this->underruns_.load());
  }
}

size_t SimSpeaker::play(const uint8_t *data, size_t length, TickType_t ticks_to_wait) {
  if (!this->is_running()) {
    this->start();
    vTaskDelay(ticks_to_wait);
    if (!this->is_running())
      return 0;
    ticks_to_wait = 0;
  }
  return this->buffer_->write_without_replacement(data, length, ticks_to_wait);
}

void SimSpeaker::task(void *param) {
  auto *self = static_cast<SimSpeaker *>(param);
  static int16_t pcm[FRAMES];
  uint32_t silent_ms = 0;
  bool playing = false;
  TickType_t wake = xTaskGetTickCount();
  while (true) {
    vTaskDelayUntil(&wake, pdMS_TO_TICKS(PERIOD_MS));
    if (!self->is_running()) {
      silent_ms = 0;
      playing = false;
      continue;
    }
    const size_t got = self->buffer_->read(pcm, sizeof(pcm), 0);
    memset(reinterpret_cast<uint8_t *>(pcm) + got, 0, sizeof(pcm) - got);
    if (got < sizeof(pcm)) {
      if (playing)
        self->underruns_++;
      silent_ms += PERIOD_MS;
      if (silent_ms >= TIMEOUT_MS)
        self->stop();
    } else {
      silent_ms = 0;
      playing = true;
    }
    const float volume = self->mute_state_ ? 0.0f : self->volume_;
    for (auto &sample : pcm)
      sample = (int16_t) (sample * volume);
    uart_write_bytes(UART_NUM_1, pcm, sizeof(pcm));
    if (got > 0)
      self->audio_output_callback_.call(got / sizeof(pcm[0]), esp_timer_get_time());
  }
}

}  // namespace esphome::i2s_audio
