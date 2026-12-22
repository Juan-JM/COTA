import json, subprocess
from pathlib import Path


def probe(path: Path, frames=False):
    fields = "stream=codec_name,width,height,time_base,avg_frame_rate:stream_side_data=rotation:format=duration,format_name"
    if frames:
        fields += ":frame=pts,best_effort_timestamp"
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-select_streams",
                "v:0",
                "-show_entries",
                fields,
                "-of",
                "json",
                str(path),
            ],
            timeout=180,
        )
    )
    if not data.get("streams"):
        raise ValueError("Sin imagen")
    return data


def sample(video, folder, start=12, end=37, interval=1.5):
    """Conservar tiempos de presentación en milisegundos sin asumir tasa constante."""
    folder.mkdir(parents=True, exist_ok=False)
    meta = probe(video)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "4",
            "-copyts",
            "-ss",
            str(start),
            "-to",
            str(end),
            "-i",
            str(video),
            "-an",
            "-vf",
            f"select=isnan(prev_selected_t)+gte(t-prev_selected_t\\,{interval}),settb=1/1000",
            "-fps_mode",
            "passthrough",
            "-enc_time_base",
            "1/1000",
            "-frame_pts",
            "1",
            "-q:v",
            "2",
            str(folder / "%08d.jpg"),
        ],
        check=True,
        timeout=300,
    )
    return {**meta, "selected_ms": [int(x.stem) for x in sorted(folder.glob("*.jpg"))]}
