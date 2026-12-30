// From https://github.com/n-IA-hane/esphome-voip-stack
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#pragma once

#include "esphome/core/defines.h"

#ifdef USE_ESPHOME_VOIP_STACK_G722

#include <cstddef>
#include <cstdint>

#include "sip_types.h"

namespace esphome::voip_stack {

// loetfon: this is G.711 A-law (PCMA, payload type 8) in G.722's place. Both
// put 160 bytes per 20 ms on the wire with an 8 kHz clock, so the rest of the
// stack does not notice. PCM stays 16 kHz mono S16LE and is resampled here.
class G722RtpCodec {
 public:
  G722RtpCodec() = default;
  G722RtpCodec(const G722RtpCodec &) = delete;
  G722RtpCodec &operator=(const G722RtpCodec &) = delete;

  bool configure(const AudioFormat *tx, const AudioFormat *rx, size_t max_payload_bytes);
  bool ready_for(const AudioFormat &tx, const AudioFormat &rx) const;
  size_t encode(const uint8_t *pcm, size_t pcm_bytes, const AudioFormat &format,
                uint8_t *payload, size_t payload_capacity);
  size_t decode(const uint8_t *payload, size_t payload_bytes, const AudioFormat &format,
                uint8_t *pcm, size_t pcm_capacity);
  void reset();
  void reset_decoder();

 protected:
  static constexpr int TAPS = 48;
  static bool supported_(const AudioFormat &format);
  int16_t filter_(float *history, float in, float gain);

  float taps_[TAPS]{};
  float tx_history_[TAPS]{};
  float rx_history_[TAPS]{};
  bool ready_{false};
};

}  // namespace esphome::voip_stack

#endif
