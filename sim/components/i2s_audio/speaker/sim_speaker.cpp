#include "sim_speaker.h"

#include <cstring>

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

/// A system call of the host, needs QEMU's -semihosting. The numbers are those of target/xtensa/xtensa-semi.c.
/// It is one step for a whole buffer. A UART takes one per byte, which costs the emulated CPU too much time.
static int host_call(int number, int arg1, int arg2, int arg3) {
  register int a2 asm("a2") = number;
  register int a3 asm("a3") = arg1;
  register int a4 asm("a4") = arg2;
  register int a5 asm("a5") = arg3;
  asm volatile("simcall" : "+r"(a2), "+r"(a3) : "r"(a4), "r"(a5) : "memory");
  return a2;
}
static constexpr int HOST_WRITE = 4;
static constexpr int HOST_OPEN = 5;
static constexpr int HOST_WRONLY_APPEND_CREATE = 0x1 | 0x8 | 0x200;

void SimSpeaker::setup() {
  static const char NAME[] = "speaker.pcm";
  this->file_ = host_call(HOST_OPEN, (int) NAME, HOST_WRONLY_APPEND_CREATE, 0644);
  this->buffer_ = ring_buffer::RingBuffer::create(BUFFER_BYTES);
  if (this->file_ < 0 || this->buffer_ == nullptr ||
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
    if (volume != 1.0f) {
      for (auto &sample : pcm)
        sample = (int16_t) (sample * volume);
    }
    host_call(HOST_WRITE, self->file_, (int) pcm, sizeof(pcm));
    if (got > 0)
      self->audio_output_callback_.call(got / sizeof(pcm[0]), esp_timer_get_time());
  }
}

}  // namespace esphome::i2s_audio
