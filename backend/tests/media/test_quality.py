from cota.modules.media.infrastructure.quality import assess, analyze
import subprocess, numpy as np, cv2


def test_sharpness_and_cut(tmp_path):
    gray = np.random.default_rng(2).integers(30, 200, (270, 480), dtype=np.uint8)
    assert assess(gray)[0]["reason"] == "usable"
    assert assess(cv2.GaussianBlur(gray, (29, 29), 6))[0]["reason"] == "blur"
    video = tmp_path / "cut.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=320x240:r=5:d=1",
            "-f",
            "lavfi",
            "-i",
            "color=white:s=320x240:r=5:d=1",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0",
            "-c:v",
            "libx264",
            str(video),
        ],
        check=True,
    )
    result = analyze(video, "video/mp4", lambda: None)
    assert result["shots"] == 2 and result["usable"] == 0
    assert len(set(x["pts"] for x in result["frames"])) == 10
