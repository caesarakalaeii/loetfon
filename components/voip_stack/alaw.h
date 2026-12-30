#pragma once
// ITU-T G.711 A-law

#include <cstdint>

namespace esphome::voip_stack {

inline uint8_t alaw_encode(int16_t sample) {
  int x = sample >> 3;  // 13 bit
  const uint8_t mask = x >= 0 ? 0xD5 : 0x55;
  if (x < 0) x = -x - 1;
  int segment = 0;
  for (int top = x >> 5; top != 0; top >>= 1) segment++;
  const int mantissa = segment < 2 ? (x >> 1) & 0x0F : (x >> segment) & 0x0F;
  return static_cast<uint8_t>((segment << 4) | mantissa) ^ mask;
}

inline int16_t alaw_decode(uint8_t code) {
  code ^= 0x55;
  const int segment = (code >> 4) & 7;
  int x = ((code & 0x0F) << 4) + 8;
  if (segment != 0) x = (x + 0x100) << (segment - 1);
  return static_cast<int16_t>(code & 0x80 ? x : -x);
}

}  // namespace esphome::voip_stack
