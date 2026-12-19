"""Write the deliverable README.txt from measured data instead of retyping numbers.

Hand-written READMEs drift: in a real run the volume was pasted from to_stl.py before that
script learned to refuse an open mesh, and the user got ~1.4 kg of filament as an estimate
for a ~200 g print. Generating the file from geometry.json removes that class of mistake.

Usage:
    python to_stl.py model.glb ./out --height 150 --json ./out/geometry.json
    python write_readme.py ./out --name "Canvas Backpack" --service "Tripo Studio" \
        --url "https://studio.tripo3d.ai/3d-model/..." --task 25f58cf8-... \
        --geometry ./out/geometry.json --prompt ./out/sources/prompt.txt
"""
import argparse
import datetime as dt
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "readme_template.md")


def human_size(path):
    try:
        n = os.path.getsize(path)
    except OSError:
        return "?"
    return f"{n / 1024 / 1024:.1f} MB" if n > 1024 * 1024 else f"{n / 1024:.0f} KB"


def find(out, pattern):
    for name in os.listdir(out):
        if re.fullmatch(pattern, name):
            return name
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="deliverable folder")
    ap.add_argument("--name", required=True)
    ap.add_argument("--service", default="", help='e.g. "Tripo Studio"')
    ap.add_argument("--url", default="")
    ap.add_argument("--task", default="")
    ap.add_argument("--date", default="")
    ap.add_argument("--prompt", default="", help="file with the prompt, if it was recovered")
    ap.add_argument("--tags", default="")
    ap.add_argument("--geometry", default=None, help="geometry.json written by to_stl.py --json")
    ap.add_argument("--tips", action="append", default=[], help="extra bullet line; repeatable")
    args = ap.parse_args()

    out = os.path.abspath(args.out)
    geo = {}
    geom_path = args.geometry or os.path.join(out, "geometry.json")
    if os.path.isfile(geom_path):
        geo = json.load(open(geom_path, encoding="utf-8"))

    model_file = find(out, r"model_color\.glb") or find(out, r".*\.glb")
    stl_file = find(out, r"model_\d+mm\.stl") or find(out, r".*\.stl")
    previews = [n for n in ("preview_color.png", "preview_color_6.png",
                            "preview_white.png", "preview_white_6.png")
                if os.path.isfile(os.path.join(out, n))]

    if "volume_cm3" in geo and geo.get("volume_cm3"):
        volume_block = f"Объём: ~{geo['volume_cm3']} см3 (меш замкнут)."
    elif geo.get("material_estimate"):
        me = geo["material_estimate"]
        volume_block = (
            "Объём («заливка на 100%») для этого меша не считается: он не замкнут\n"
            f"({geo.get('shells') or '?'} отдельных оболочек), и signed volume даёт мусорные цифры.\n"
            f"Площадь поверхности: ~{geo.get('surface_cm2', '?')} см2.\n"
            f"Ориентир по пластику: ~{me['volume_cm3']} см3 / ~{me['grams']:.0f} г при "
            f"{me['wall_mm']} мм стенках ({me['density_g_cm3']} г/см3). Точную цифру даёт слайсер."
        )
    else:
        volume_block = "Запустите to_stl.py --json, чтобы посчитать пятно и объём."

    print_block = volume_block
    if geo.get("watertight") is False:
        print_block += ("\nМеш не watertight. Слайсер это лечит: Bambu Studio — правый клик "
                        "по объекту -> Fix model.")

    previews_block = "\n".join(
        f"{p:<22}" + {"preview_color.png": "С текстурами, прямо.",
                      "preview_color_6.png": "С текстурами, коллаж 6 ракурсов.",
                      "preview_white.png": "Белая (глина), прямо.",
                      "preview_white_6.png": "Белая (глина), коллаж 6 ракурсов."}[p]
        for p in previews) or "не рендерились"

    prompt = "не восстановлен (в кэше его нет — см. sources/ и references/sources-and-console.md)"
    if args.prompt and os.path.isfile(args.prompt):
        prompt = open(args.prompt, encoding="utf-8").read().strip() or prompt

    source_block = ""
    if args.url:
        source_block += f"Страница: {args.url}\n"
    if args.service:
        source_block += f"Сервис: {args.service}\n"
    source_block += "Источник: HTTP-кэш браузера (модель, которую отдал сам вьювер сайта).\n"

    tips = list(args.tips) or [
        "Тонкие элементы (лямки, ручки, пальцы) хрупкие: поддержки, брим, минимум 2 периметра.",
        "Если слайсер ругается на геометрию: правый клик по объекту -> Fix model.",
        "Цвет в слайсере не используется — STL только про форму. Превью нужны как референс.",
    ]
    if geo.get("faces", 10 ** 9) < 20_000:
        tips.append(f"Меш низкополигональный ({geo['faces']} треугольников): силуэт будет "
                    "гранёным. Это либо face_limit проекта, либо облегчённый меш для вьювера — "
                    "проверьте настройки генерации на сайте.")

    html = open(TEMPLATE, encoding="utf-8").read()
    values = {
        "NAME": args.name,
        "SERVICE_LINE": f" из {args.service}" if args.service else "",
        "SOURCE_BLOCK": source_block,
        "PROMPT": prompt,
        "TAGS": args.tags or "—",
        "DATE": args.date or dt.datetime.fromtimestamp(os.path.getmtime(out)).strftime("%d.%m.%Y %H:%M"),
        "TASK_ID": args.task or "—",
        "MODEL_FILE": f"{model_file or 'model_color.glb'} ({human_size(os.path.join(out, model_file))})"
                      if model_file else "model_color.glb",
        "STL_FILE": f"{stl_file} ({human_size(os.path.join(out, stl_file))})"
                    if stl_file else "model_150mm.stl",
        "HEIGHT": f"{geo.get('height_mm', 0):g}" if geo.get("height_mm") else "?",
        "FACES": f"{geo.get('faces', 0):,}".replace(",", " ") if geo.get("faces") else "?",
        "FOOTPRINT": " x ".join(f"{float(v):.1f}" for v in geo.get("footprint_mm", ["?", "?"])),
        "PREVIEWS_BLOCK": previews_block,
        "PRINT_BLOCK": print_block,
        "TIPS_BLOCK": "\n".join(f"* {t}" for t in tips),
    }
    for key, value in values.items():
        html = html.replace("{{" + key + "}}", str(value))

    path = os.path.join(out, "README.txt")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"written {path} ({os.path.getsize(path) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
