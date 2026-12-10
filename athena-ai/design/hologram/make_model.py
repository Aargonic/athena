"""Turn the downloaded "Athena's Sentinel" model into the file her hologram loads.

  python make_model.py <path to athenas-sentinel.zip> <output .stl>

Reads source/model.glb from the Sketchfab zip (CC BY 4.0, Ded Makar; see CREDITS.md), and writes
a binary STL with a surface direction (normal) per triangle, which the hologram's light needs.
The zip is only read, never extracted. Run with `python -I`.
"""
import json
import math
import struct
import sys
import zipfile


def main(zip_path: str, out_path: str) -> None:
    with zipfile.ZipFile(zip_path) as z:
        d = z.read("source/model.glb")
    clen = struct.unpack("<I", d[12:16])[0]
    js = json.loads(d[20:20 + clen])
    binoff = 20 + clen + 8

    def acc(i):
        a = js["accessors"][i]
        bv = js["bufferViews"][a["bufferView"]]
        start = binoff + bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        fmt, size = {5126: ("f", 4), 5125: ("I", 4), 5123: ("H", 2), 5121: ("B", 1)}[a["componentType"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        stride = bv.get("byteStride", size * n)
        return [struct.unpack_from("<" + fmt * n, d, start + k * stride) for k in range(a["count"])]

    prim = js["meshes"][0]["primitives"][0]
    pos = acc(prim["attributes"]["POSITION"])
    idx = [t[0] for t in acc(prim["indices"])] if "indices" in prim else list(range(len(pos)))
    tris = len(idx) // 3
    with open(out_path, "wb") as f:
        f.write(b"Athena's Sentinel, Ded Makar, CC BY 4.0".ljust(80, b" "))
        f.write(struct.pack("<I", tris))
        for t in range(tris):
            a, b, c = pos[idx[3 * t]], pos[idx[3 * t + 1]], pos[idx[3 * t + 2]]
            u = [b[i] - a[i] for i in range(3)]
            w = [c[i] - a[i] for i in range(3)]
            nx, ny, nz = u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            f.write(struct.pack("<12f", nx / ln, ny / ln, nz / ln, *a, *b, *c))
            f.write(b"\0\0")
    print(f"{tris} triangles -> {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
