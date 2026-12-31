#pragma once

#include <atomic>
#include <memory>

#include "esphome/components/ring_buffer/ring_buffer.h"
#include "esphome/components/speaker/speaker.h"
#include "esphome/core/component.h"

namespace esphome::i2s_audio {

/// Plays in real time, like the DMA of the real driver, and appends what would be heard to
/// speaker.pcm on the host, as 16 bit mono PCM at 16 kHz.
class SimSpeaker : public speaker::Speaker, public Component {
 public:
  void setup() override;
  void loop() override;
  void start() override { this->wanted_ = true; }
  void stop() override { this->wanted_ = false; }
  size_t play(const uint8_t *data, size_t length, TickType_t ticks_to_wait) override;
  size_t play(const uint8_t *data, size_t length) override { return this->play(data, length, 0); }
  bool has_buffered_data() const override { return this->buffer_->available() > 0; }

 protected:
  static void task(void *param);

  std::unique_ptr<ring_buffer::RingBuffer> buffer_;
  int file_{-1};
  std::atomic<bool> wanted_{false};
  std::atomic<uint32_t> underruns_{0};
};

}  // namespace esphome::i2s_audio
