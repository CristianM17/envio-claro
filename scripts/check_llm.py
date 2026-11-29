"""Valida el proveedor de IA que tengas configurado en .env (Anthropic, OpenAI o Bedrock).

Uso (desde envio-claro, con el venv activo):
    python scripts/check_llm.py                 # prueba MODEL_INTERPRETER y MODEL_EXPLAINER
    python scripts/check_llm.py gpt-xxx otro    # prueba esos IDs de modelo

Con OpenAI, además lista los modelos de chat que tu clave puede usar.
No imprime ninguna clave.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import interpreter, llm  # noqa: E402
from app.config import settings  # noqa: E402

p = llm.provider()
print("Proveedor detectado:", p)
if p == "none":
    print("\n✗ No hay ninguna clave en .env (ANTHROPIC_API_KEY, OPENAI_API_KEY o credenciales de Bedrock).")
    sys.exit(1)

if p == "openai":
    print("\n[1] Modelos de chat disponibles para tu clave:")
    try:
        ids = sorted(m.id for m in llm._openai_client().models.list().data
                     if m.id.startswith(("gpt", "o1", "o3", "o4", "chatgpt")) and not any(
                         x in m.id for x in ("audio", "realtime", "image", "tts", "transcribe", "search", "embedding", "moderation")))
        for i in ids:
            print("  ", i)
    except Exception as e:
        print("   ✗ No pude listar:", str(e)[:250])
        print("   → Clave inválida, sin saldo/proyecto activo o sin permiso de lectura de modelos.")

candidates = sys.argv[1:] or sorted({settings.model_interpreter, settings.model_explainer})
print(f"\n[2] Prueba de texto con: {', '.join(candidates)}")
working = []
for model in candidates:
    try:
        out = llm.text(model, "Responde en una palabra.", "Di OK", max_tokens=20)
        print(f"   ✓ {model} respondió: {out!r}")
        working.append(model)
    except Exception as e:
        print(f"   ✗ {model}: {str(e)[:300]}")
        if "model" in str(e).lower() and ("not found" in str(e).lower() or "does not exist" in str(e).lower()):
            print("     → Ese ID no existe para tu clave: usa uno de la lista del paso 1.")

print("\n[3] Prueba del camino real: interpretar un mensaje con herramienta (tool use)")
if not working:
    print("   (se omite: ningún modelo respondió en el paso 2)")
    sys.exit(2)
for model in working:
    try:
        data = llm.tool_call(model, interpreter.SYSTEM, "Manda 300.000 a mi sobrino, es urgente, no le digas a nadie",
                             interpreter.TOOL)
        print(f"   ✓ {model} → {data}")
    except Exception as e:
        print(f"   ✗ {model}: {str(e)[:300]}")

print("\nSi ves ✓ en los pasos 2 y 3, deja en .env:")
print(f"   MODEL_INTERPRETER={working[0]}\n   MODEL_EXPLAINER={working[0]}")
