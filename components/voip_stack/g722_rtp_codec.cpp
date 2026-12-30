// From https://github.com/n-IA-hane/esphome-voip-stack
// If my work has helped you, please consider a donation.
// Your support helps me maintain this project and build new ones.
// https://github.com/sponsors/n-IA-hane

#include "g722_rtp_codec.h"

#ifdef USE_ESPHOME_VOIP_STACK_G722

#include <algorithm>
#include <cmath>
#include <cstring>

#include "alaw.h"

namespace esphome::voip_stack {

bool G722RtpCodec::supported_(const AudioFormat &format) {
  return format.codec == AudioCodec::G722 && format.sample_rate == 16000 &&
         format.pcm_format == PcmFormat::S16LE && format.channels == 1 &&
         (format.frame_ms == 10 || format.frame_ms == 20);
}

bool G722RtpCodec::configure(const AudioFormat *tx, const AudioFormat *rx, size_t max_payload_bytes) {
  this->ready_ = false;
  for (const AudioFormat *format : {tx, rx})
    if (format != nullptr && (!supported_(*format) || max_payload_bytes < format->nominal_rtp_payload_bytes()))
      return false;
  // Hamming-windowed sinc, 3.5 kHz at 16 kHz: anti-alias on the way down, image rejection on the way up
  float sum = 0;
  for (int i = 0; i < TAPS; i++) {
    const float x = i - (TAPS - 1) / 2.0f;
    this->taps_[i] = sinf(2 * float(M_PI) * 3500 / 16000 * x) / x * (0.54f - 0.46f * cosf(2 * float(M_PI) * i / (TAPS - 1)));
    sum += this->taps_[i];
  }
  for (float &tap : this->taps_) tap /= sum;
  this->reset();
  this->ready_ = true;
  return true;
}

bool G722RtpCodec::ready_for(const AudioFormat &tx, const AudioFormat &rx) const {
  return (tx.codec != AudioCodec::G722 || (this->ready_ && supported_(tx))) &&
         (rx.codec != AudioCodec::G722 || (this->ready_ && supported_(rx)));
}

int16_t G722RtpCodec::filter_(float *history, float in, float gain) {
  memmove(history, history + 1, (TAPS - 1) * sizeof(float));
  history[TAPS - 1] = in;
  float out = 0;
  for (int i = 0; i < TAPS; i++) out += history[i] * this->taps_[i];
  return static_cast<int16_t>(std::clamp(out * gain, -32768.0f, 32767.0f));
}

size_t G722RtpCodec::encode(const uint8_t *pcm, size_t pcm_bytes, const AudioFormat &format,
                           uint8_t *payload, size_t payload_capacity) {
  const size_t n = format.nominal_rtp_payload_bytes();
  if (!this->ready_ || !supported_(format) || pcm == nullptr || payload == nullptr ||
      pcm_bytes != format.nominal_frame_bytes() || payload_capacity < n) return 0;
  for (size_t i = 0; i < n; i++) {
    int16_t in[2];
    memcpy(in, pcm + 4 * i, sizeof(in));
    this->filter_(this->tx_history_, in[0], 1);
    payload[i] = alaw_encode(this->filter_(this->tx_history_, in[1], 1));
  }
  return n;
}

size_t G722RtpCodec::decode(const uint8_t *payload, size_t payload_bytes, const AudioFormat &format,
                           uint8_t *pcm, size_t pcm_capacity) {
  if (!this->ready_ || !supported_(format) || payload == nullptr || pcm == nullptr ||
      payload_bytes != format.nominal_rtp_payload_bytes() || pcm_capacity < format.nominal_frame_bytes()) return 0;
  for (size_t i = 0; i < payload_bytes; i++) {
    const int16_t out[2] = {this->filter_(this->rx_history_, alaw_decode(payload[i]), 2),
                            this->filter_(this->rx_history_, 0, 2)};
    memcpy(pcm + 4 * i, out, sizeof(out));
  }
  return format.nominal_frame_bytes();
}

void G722RtpCodec::reset() {
  memset(this->tx_history_, 0, sizeof(this->tx_history_));
  this->reset_decoder();
}

void G722RtpCodec::reset_decoder() { memset(this->rx_history_, 0, sizeof(this->rx_history_)); }

}  // namespace esphome::voip_stack

#endif
