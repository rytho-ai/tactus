// One damped mode for instruments.modal. Compile against native.HEADER.
// The two state slots hold the previous two output samples.
#include "tactus_audio.h"
#include <cmath>

namespace {
// Generate indices and names together so reordering cannot swap controls.
#define RING_CONTROLS(X) X(frequency_hz) X(decay_s)
#define INDEX(name) name,
#define NAME(name) #name,
enum Control { RING_CONTROLS(INDEX) count };
constexpr const char *names[] = { RING_CONTROLS(NAME) };
#undef INDEX
#undef NAME
#undef RING_CONTROLS
constexpr TactusAudioInfo info{1, 1, 2, count, names};
}

TACTUS_AUDIO_EXPORT const TactusAudioInfo *ring_info_v1(void) {
    return &info;
}

TACTUS_AUDIO_EXPORT int32_t ring_v1(const TactusAudioBlock *block) {
    const double hz = block->params[frequency_hz];
    const double decay = block->params[decay_s];
    if (hz <= 0 || hz >= block->sample_rate / 2 || decay <= 0) return 1;

    const double theta = 2 * std::acos(-1.0) * hz / block->sample_rate;
    const double r = std::exp(-std::log(1000.0) / (decay * block->sample_rate));
    const double drive = std::sin(theta);
    const double feedback = 2 * r * std::cos(theta);
    double last = block->state[0], older = block->state[1];
    for (uint64_t i = 0; i < block->frames; ++i) {
        const double y = drive * block->input[i] + feedback * last - r * r * older;
        block->output[i] = y;
        older = last;
        last = y;
    }
    block->state[0] = last;
    block->state[1] = older;
    return 0;
}
