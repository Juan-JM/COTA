import argparse
import base64
import io
import json
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

from comparar_qwen import models, normalize


ROOT = Path(__file__).resolve().parent
COLORS = {
    'crack': '#ffca52', 'spalling': '#ff825e', 'stain': '#65bfff',
    'peeling_paint': '#c8a3ff', 'biological_growth': '#8cd667',
    'efflorescence': '#f3f0dc',
}


def read_json(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (ValueError, OSError):
        return default


def image_data(image, kind='PNG', **kwargs):
    data = io.BytesIO()
    image.save(data, format=kind, **kwargs)
    return f'data:image/{kind.lower()};base64,' + base64.b64encode(data.getvalue()).decode('ascii')


def photograph(path):
    with Image.open(path) as image:
        photo = ImageOps.exif_transpose(image).convert('RGB')
        preview = photo.copy()
        preview.thumbnail((112, 112), Image.Resampling.LANCZOS)
        return (image_data(photo, 'JPEG', quality=92, optimize=True),
                image_data(preview, 'JPEG', quality=82, optimize=True))


def mask_data(path, color, reference=False):
    if not path.exists():
        return None
    with Image.open(path) as image:
        mask = image.convert('L').point(lambda value: 255 if value else 0)
    rgb = tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))
    layer = Image.new('RGBA', mask.size, rgb + (0,))
    if reference:
        outline = ImageOps.invert(mask.filter(ImageFilter.MinFilter(5)))
        from PIL import ImageChops
        outline = ImageChops.multiply(mask, outline)
        alpha = ImageChops.lighter(mask.point(lambda value: 43 if value else 0), outline)
    else:
        alpha = mask.point(lambda value: 158 if value else 0)
    layer.putalpha(alpha)
    return image_data(layer, optimize=True)


def build(root):
    meta = read_json(root / 'meta.json', [])
    open_stats = read_json(root / 'open.json', {})
    photos = []
    for n, entry in enumerate(meta, 1):
        key = f'{n:02}'
        ref_class = 'crack' if n <= 2 else 'spalling' if n <= 5 else None
        truth = mask_data(root / f'gt-{n}.png', '#4ce7ef', reference=True) if ref_class else None
        path = root / f'{key}.png'
        image, preview = photograph(path) if path.exists() else (None, None)
        photo = dict(entry, number=key, referenceClass=ref_class, truth=truth,
                     image=image, preview=preview, results=[])
        stats = read_json(root / f'sam-{key}.json', {})
        for i, model in enumerate(models):
            identifier = f'{i}-{key}'
            row = read_json(root / f'{identifier}.json')
            if row is None:
                photo['results'].append(None)
                continue
            try:
                answer = row['response']['choices'][0]['message']['content']
                items, issues = normalize(answer)
            except (KeyError, TypeError, IndexError, AttributeError):
                items, issues, answer = [], ['No se pudo interpretar la respuesta del modelo'], ''
            for j, item in enumerate(items):
                item['mask'] = mask_data(root / f'mask-{identifier}-{j}.png', COLORS.get(item['label'], '#ffffff'))
            segmentation = stats.get(identifier, {})
            result = dict(seconds=row.get('seconds'), load=row.get('load'), items=items,
                          issues=issues, raw=answer, **segmentation)
            if not items and not issues and truth and 'dice' not in result:
                result['dice'] = 0
            if not ref_class:
                result.pop('dice', None)
            photo['results'].append(result)
        open_row = open_stats.get(key)
        open_mask = mask_data(root / f'open-{key}.png', COLORS['crack'])
        photo['results'].append(dict(open_row, openMask=open_mask) if open_row is not None else None)
        photos.append(photo)
    return {'models': [*models, 'OpenCrack'], 'photos': photos, 'colors': COLORS}


def main():
    parser = argparse.ArgumentParser(description='Generar informe interactivo autocontenido de recortes.')
    parser.add_argument('--input', type=Path, default=Path('tmp/recortes'))
    parser.add_argument('--output', type=Path, default=Path('tmp/motores').resolve().parent / 'Visor-Cota3D.html')
    args = parser.parse_args()
    data = json.dumps(build(args.input), ensure_ascii=False).replace('</', '<\\/')
    template = (ROOT / 'visor_recortes.html').read_text(encoding='utf-8')
    video = ROOT.parent.parent / 'Cota3D-descenso-con-hallazgo.mp4'
    template = template.replace('VIDEO_DATA','data:video/mp4;base64,' + base64.b64encode(video.read_bytes()).decode('ascii'))
    test = read_json(args.input / 'reserve-open.json')['summary']
    description = (
        f"OpenCrack obtuvo {test['dice']:.2%} de Dice, {test['precision']:.2%} de precisión y "
        f"{test['recall']:.2%} de sensibilidad en {test['seconds']:.2f} s por foto. "
        "El piloto FCD multifuente obtuvo 54,85% de Dice, 52,29% de precisión y 57,68% de sensibilidad. "
        "Misma prueba oficial de CUBIT y métricas agregadas por píxel. La independencia por inmueble sigue sin verificar. "
        "OpenCrack usó ventanas de 256 px, solape del 50 % y una pasada sin reflejos."
    )
    template = template.replace('RESERVE_DATA',description)
    args.output.write_text(template.replace('/*REPORT_DATA*/', data, 1), encoding='utf-8')
    print(f'{args.output}: {args.output.stat().st_size / 1024**2:.1f} MiB')


if __name__ == '__main__':
    main()
