// Unit vectors arrive row-major from CORTEX. Build with c++ or nvcc -x cu.
#include <cstddef>
#ifdef __CUDACC__
#include <cuda_runtime.h>

__global__ void products(const float* rows, const float* query, float* out, int d) {
    __shared__ float partial[128];
    const int t = threadIdx.x;
    float sum = 0.f;
    for (int j=t; j<d; j+=128) sum += rows[blockIdx.x*d+j] * query[j];
    partial[t]=sum;
    __syncthreads();
    for (int stride=64; stride>0; stride/=2) {
        if(t<stride) partial[t]+=partial[t+stride];
        __syncthreads();
    }
    if(t==0) out[blockIdx.x]=partial[0];
}
#endif

extern "C" int similarities(const float* rows, const float* query, float* out, int n, int d) {
    if (!rows || !query || !out || n<1 || n>4096 || d<1 || d>4096) return 1;
#ifdef __CUDACC__
    float* buffer=nullptr;
    if(cudaMalloc(&buffer, sizeof(float)*(n*d+d+n))!=cudaSuccess) return 2;
    float* q=buffer+n*d;
    float* y=q+d;
    int status=3;
    if(cudaMemcpy(buffer,rows,n*d*sizeof(float),cudaMemcpyHostToDevice)==cudaSuccess &&
       cudaMemcpy(q,query,d*sizeof(float),cudaMemcpyHostToDevice)==cudaSuccess) {
        products<<<n,128>>>(buffer,q,y,d);
        if(cudaGetLastError()==cudaSuccess &&
           cudaMemcpy(out,y,n*sizeof(float),cudaMemcpyDeviceToHost)==cudaSuccess) status=0;
    }
    cudaFree(buffer);
    return status;
#else
    for(int i=0;i<n;++i) {
        float sum=0;
        for(int j=0;j<d;++j) sum+=rows[i*d+j]*query[j];
        out[i]=sum;
    }
    return 0;
#endif
}
