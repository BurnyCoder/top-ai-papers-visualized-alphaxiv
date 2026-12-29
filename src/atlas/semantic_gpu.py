"""Assign Faiss product codes by direct squared L2 distance without materializing a distance table."""
import numpy as np


# One warp handles all 256 candidates in a subquantizer. Each lane computes eight distances,
# reading adjacent values from transposed books. The lowest index wins an exact tie.
# https://developer.nvidia.com/blog/using-cuda-warp-level-primitives/
# https://docs.cupy.dev/en/stable/reference/generated/cupy.RawKernel.html
_KERNEL = r"""
extern "C" __global__ void nearest(const float *rows, const float *books,
                                   unsigned char *codes, int n) {
    const int row = blockIdx.x * (blockDim.x / 32) + threadIdx.x / 32;
    if (row >= n) return;
    const int lane = threadIdx.x % 32, group = blockIdx.y, m = gridDim.y;
    const float *x = rows + (row * m + group) * WIDTH;
    const float *c = books + group * WIDTH * 256 + lane;
    float distances[8] = {};
    #pragma unroll 4
    for (int j = 0; j < WIDTH; ++j) {
        float value = x[j];
        #pragma unroll
        for (int k = 0; k < 8; ++k) {
            float delta = value - c[256 * j + k * 32];
            distances[k] += delta * delta;
        }
    }
    float best = distances[0];
    int code = lane;
    #pragma unroll
    for (int k = 1; k < 8; ++k) {
        if (distances[k] < best) {
            best = distances[k];
            code = lane + k * 32;
        }
    }
    for (int delta = 16; delta; delta /= 2) {
        float value = __shfl_down_sync(0xffffffff, best, delta);
        int index = __shfl_down_sync(0xffffffff, code, delta);
        if (value < best || (value == best && index < code)) {
            best = value;
            code = index;
        }
    }
    if (!lane) codes[row * m + group] = (unsigned char)code;
}
"""


class NearestCodes:
    def __init__(self, xp, books):
        self.xp = xp
        self.m, count, self.width = books.shape
        if count != 256 or books.dtype != np.float32:
            raise ValueError("Expected 8-bit Faiss subquantizers")
        self.books = xp.asarray(np.ascontiguousarray(books.transpose(0, 2, 1)))
        self.kernel = xp.RawKernel(_KERNEL, "nearest", options=(f"-DWIDTH={self.width}",))

    def __call__(self, batch):
        n = len(batch)
        if (batch.shape != (n, self.m*self.width) or batch.dtype != np.float32
                or not batch.flags.c_contiguous or n*batch.shape[1] >= 2**31):
            raise ValueError("Invalid GPU assignment batch")
        codes = self.xp.empty((n, self.m), self.xp.uint8)
        self.kernel(((n+7)//8, self.m), (256,), (batch, self.books, codes, np.int32(n)))
        return codes.get()
