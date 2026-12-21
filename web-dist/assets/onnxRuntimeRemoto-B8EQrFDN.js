const e="https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.wasm.min.mjs",n=await import(e),s=n.env,t=n.Tensor,o=n.InferenceSession;export{o as InferenceSession,t as Tensor,s as env};
