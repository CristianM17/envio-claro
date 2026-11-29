"""Valida Amazon Bedrock paso a paso y dice qué corregir.

Uso (desde la carpeta envio-claro, con el venv activo):
    python scripts/check_bedrock.py                      # prueba el modelo de MODEL_INTERPRETER / MODEL_EXPLAINER
    python scripts/check_bedrock.py amazon.nova-lite-v1:0 us.anthropic.claude-haiku-...   # prueba estos IDs

Lee las credenciales de .env (AWS_BEARER_TOKEN_BEDROCK, o AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY, y AWS_REGION).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import interpreter, llm  # noqa: E402
from app.config import settings  # noqa: E402


def step(n, title):
    print(f"\n[{n}] {title}")


def hint(err: str) -> str:
    e = err.lower()
    if "use case" in e or "submit use case" in e:
        return "→ Falta el formulario de 'caso de uso' de Anthropic (una vez por cuenta). Consola de Bedrock → Model catalog → un modelo Anthropic → completa el formulario y espera unos minutos."
    if "accessdenied" in e or "not authorized" in e:
        return "→ El usuario/clave no tiene permiso (política AmazonBedrockFullAccess) o el modelo no está habilitado en esta región."
    if "on-demand throughput" in e or "inference profile" in e:
        return "→ Ese modelo exige un perfil de inferencia: usa el ID con prefijo de región (por ejemplo 'us.anthropic....') de la lista del paso 2."
    if "could not resolve" in e or "endpoint" in e:
        return "→ Región incorrecta o sin internet. Revisa AWS_REGION."
    if "security token" in e or "invalid" in e and "token" in e or "signature" in e:
        return "→ Credenciales inválidas o vencidas. Genera una clave nueva."
    if "throttl" in e or "too many" in e:
        return "→ Límite de peticiones: espera un minuto y reintenta."
    return "→ Copia este mensaje y pásamelo."


print("Proveedor detectado:", llm.provider(), "| región:", settings.aws_region)
if llm.provider() != "bedrock":
    print("\n✗ No hay credenciales de Bedrock en .env.")
    print("  Pon AWS_BEARER_TOKEN_BEDROCK=<clave de API de Bedrock>  (o AWS_ACCESS_KEY_ID y AWS_SECRET_ACCESS_KEY)")
    print("  y, si hay una ANTHROPIC_API_KEY, pon LLM_PROVIDER=bedrock para forzarlo.")
    sys.exit(1)
settings.llm_provider = "bedrock"

client = llm._bedrock_client()
control = None
try:
    import boto3
    control = boto3.client("bedrock", region_name=settings.aws_region,
                           **({"aws_access_key_id": settings.aws_access_key_id,
                               "aws_secret_access_key": settings.aws_secret_access_key}
                              if settings.aws_access_key_id else {}))
except Exception as e:
    print("(no pude crear el cliente de catálogo:", e, ")")

step(1, "¿Qué modelos hay en esta región?")
available = []
if control:
    try:
        for provider in ("Anthropic", "Amazon"):
            models = control.list_foundation_models(byProvider=provider)["modelSummaries"]
            for m in models:
                if "TEXT" in m.get("outputModalities", []):
                    available.append(m["modelId"])
                    print(f"   {m['modelId']:<62} {','.join(m.get('inferenceTypesSupported', []))}")
    except Exception as e:
        print("   No pude listar (puede faltar el permiso ListFoundationModels):", str(e)[:200])
step(2, "Perfiles de inferencia (los modelos de Anthropic suelen exigirlos)")
profiles = []
if control:
    try:
        for p in control.list_inference_profiles(typeEquals="SYSTEM_DEFINED")["inferenceProfileSummaries"]:
            if "anthropic" in p["inferenceProfileId"] or "amazon" in p["inferenceProfileId"]:
                profiles.append(p["inferenceProfileId"])
                print("  ", p["inferenceProfileId"])
    except Exception as e:
        print("   No pude listar perfiles:", str(e)[:200])

candidates = sys.argv[1:] or sorted({settings.model_interpreter, settings.model_explainer})
step(3, f"Prueba de texto con: {', '.join(candidates)}")
working = []
for model in candidates:
    try:
        resp = client.converse(modelId=model, messages=[{"role": "user", "content": [{"text": "Responde solo: OK"}]}],
                               inferenceConfig={"maxTokens": 20})
        out = resp["output"]["message"]["content"][0].get("text", "").strip()
        print(f"   ✓ {model} respondió: {out!r}")
        working.append(model)
    except Exception as e:
        print(f"   ✗ {model}\n     {str(e)[:300]}\n     {hint(str(e))}")

step(4, "Prueba del camino real: interpretar un pedido con herramienta (tool use)")
if not working:
    print("   (se omite: ningún modelo respondió en el paso 3)")
    sys.exit(2)
for model in working:
    try:
        data = llm.tool_call(model, interpreter.SYSTEM, "Manda 300.000 a mi sobrino, es urgente, no le digas a nadie", interpreter.TOOL)
        print(f"   ✓ {model} → {data}")
    except Exception as e:
        print(f"   ✗ {model}: {str(e)[:300]}\n     {hint(str(e))}")

print("\nSi viste ✓ en los pasos 3 y 4, pon en .env:")
print(f"   LLM_PROVIDER=bedrock\n   MODEL_INTERPRETER={working[0]}\n   MODEL_EXPLAINER={working[0]}")
