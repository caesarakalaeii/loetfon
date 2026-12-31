#pragma once

#include <atomic>

#include "esphome/components/microphone/microphone.h"
#include "esphome/core/component.h"

namespace esphome::i2s_audio {

/// Hears a 440 Hz tone, 32 bit mono at 16 kHz, in the 16 ms pieces the real driver delivers.
class SimMicrophone : public microphone::Microphone, public Component {
 public:
  void setup() override;
  void loop() override;
  void start() override { this->listeners_++; }
  void stop() override {
    if (this->listeners_ > 0)
      this->listeners_--;
  }

 protected:
  static void task(void *param);

  std::atomic<int> listeners_{0};
};

}  // namespace esphome::i2s_audio
