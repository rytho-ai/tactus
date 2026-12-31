/* Tactus offline audio ABI v1. Include this file from C11 or C++17.
 *
 * For symbol "echo", export these two functions with TACTUS_AUDIO_EXPORT:
 *   const TactusAudioInfo *echo_info_v1(void);
 *   int32_t echo_v1(const TactusAudioBlock *block);
 * Use the platform's default C calling convention and natural struct layout.
 * Freeze the layout for v1. Incompatible changes require new symbol suffixes.
 */
#ifndef TACTUS_AUDIO_H
#define TACTUS_AUDIO_H

#include <stdint.h>

#ifdef __cplusplus
#define TACTUS_AUDIO_LINKAGE extern "C"
#else
#define TACTUS_AUDIO_LINKAGE extern
#endif
#if defined(_WIN32)
#define TACTUS_AUDIO_EXPORT TACTUS_AUDIO_LINKAGE __declspec(dllexport)
#else
#define TACTUS_AUDIO_EXPORT TACTUS_AUDIO_LINKAGE __attribute__((visibility("default")))
#endif

/* Returned metadata and all names must remain immutable for the library's lifetime.
 * Channel counts are per frame. Use zero inputs for generators, at least one output.
 * State and parameter counts are numbers of doubles, not byte sizes.
 * Names are distinct NUL-terminated ASCII identifiers in block->params order.
 */
typedef struct {
    uint32_t inputs;
    uint32_t outputs;
    uint32_t state_count;
    uint32_t param_count;
    const char *const *names;
} TactusAudioInfo;

/* Buffers belong to the host and only live for this call. Never retain pointers.
 * Audio is interleaved: frame i, channel c is at i * channel_count + c.
 * Input and output do not alias. Absent input, params and state are NULL.
 * Each parameter is constant for the block. State starts at zero per instance.
 * On success fill every output sample, leave finite state and return zero.
 * Signal failure with a nonzero status. Never throw across the C boundary.
 */
typedef struct {
    const double *input;
    double *output;
    uint64_t frames;
    double sample_rate;
    uint32_t inputs;
    uint32_t outputs;
    const double *params;
    double *state;
} TactusAudioBlock;

#endif
