import { Card } from "../components/ui";

const INFO: Record<string, { title: string; phase: number; points: string[] }> = {
  onnx: { title: "ONNX Conversion", phase: 2, points: ["Pick a trained PyTorch model version from the registry", "Set input shape, dynamic batch and opset", "Export, validate the graph with onnx.checker and compare PyTorch vs ONNX Runtime outputs", "Store the .onnx file with its tensor information in the registry"] },
  tensorrt: { title: "TensorRT Optimization Studio", phase: 2, points: ["Build FP32, FP16 or INT8 (with calibration) engines on a chosen GPU", "Set min/opt/max shape profiles and watch the build log", "Benchmark PyTorch vs ONNX Runtime vs TensorRT on identical inputs: latency, throughput, memory, accuracy and speed-up"] },
  triton: { title: "Triton Inference Server", phase: 3, points: ["Generate model repositories and config.pbtxt automatically", "Deploy, stop, restart and version models with dynamic batching and instance groups", "REST and gRPC endpoints, health, request logs, p95 latency and an API test console"] },
  llm: { title: "Local LLM Hosting", phase: 4, points: ["Import Llama, Qwen, Gemma, Phi, Mistral or SmolLM models subject to their licences", "GPU memory estimate before loading; vLLM, TensorRT-LLM, Transformers or Ollama runtimes", "Streaming chat, REST API, prompt templates and token usage"] },
  finetune: { title: "LLM Fine-Tuning Studio", phase: 5, points: ["LoRA, QLoRA and full fine-tuning with Transformers, PEFT, TRL and bitsandbytes", "Tokenisation preview, loss and perplexity charts", "Side-by-side chat: base model versus fine-tuned model, then deploy"] },
  api: { title: "API Playground", phase: 1, points: ["Every endpoint is documented and can be tried in the interactive OpenAPI page", "Sign in there with an API key (X-API-Key header) or a bearer token"] },
};

export default function Later({ kind }: { kind: string }) {
  const i = INFO[kind];
  return (
    <div className="space-y-6 max-w-3xl">
      <div><h1 className="h1">{i.title}</h1><p className="muted">{i.phase === 1 ? "Available now." : `This module is built in Phase ${i.phase}. The database tables and API routes are already reserved for it.`}</p></div>
      <Card title={i.phase === 1 ? "What you can do" : "What it will do"}><ul className="list-disc pl-5 space-y-1 text-sm">{i.points.map(p => <li key={p}>{p}</li>)}</ul>
        {kind === "api" && <a className="btn-primary mt-4" href="/api/docs" target="_blank" rel="noreferrer">Open the API documentation</a>}</Card>
    </div>
  );
}
