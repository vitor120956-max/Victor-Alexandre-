// Runtime version pinned with the Whisper model integration. Keeping ONNX WASM
// out of web-dist avoids shipping ~44 MiB duplicated into every APK; the
// versioned CDN files are fetched by the device browser and retained by its
// immutable HTTP cache. User audio never uses this network path.
const runtimeUrl = 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.wasm.min.mjs';
const runtime = await import(/* @vite-ignore */ runtimeUrl);

export const env = runtime.env;
export const Tensor = runtime.Tensor;
export const InferenceSession = runtime.InferenceSession;
