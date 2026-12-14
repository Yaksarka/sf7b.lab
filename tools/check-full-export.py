"""Сверка PNG из FullExportTest без загрузки всего полотна в память."""
import hashlib
import math
from pathlib import Path
import struct
import sys
import zlib

import numpy as np


def rows(path, w, h):
    # PngWriter выпускает RGBA8 с фильтрами Sub и Up.
    with path.open("rb") as f:
        assert f.read(8) == b"\x89PNG\r\n\x1a\n"
        decoder = zlib.decompressobj()
        data = bytearray()
        prior = np.zeros((w, 4), dtype=np.uint8)
        stride = 4*w+1
        header = False
        while True:
            size, kind = struct.unpack(">I4s", f.read(8))
            payload = f.read(size)
            assert zlib.crc32(kind+payload) == int.from_bytes(f.read(4), "big")
            if kind == b"IHDR":
                assert struct.unpack(">IIBBBBB", payload) == (w,h,8,6,0,0,0)
                header = True
            elif kind == b"IDAT":
                assert header
                data.extend(decoder.decompress(payload))
                offset = 0
                while len(data)-offset >= stride:
                    mode = data[offset]
                    row = np.frombuffer(data, dtype=np.uint8, count=w*4, offset=offset+1).reshape(w,4).copy()
                    if mode == 1:
                        np.cumsum(row, axis=0, dtype=np.uint8, out=row)
                    else:
                        assert mode == 2
                        row += prior
                    yield row
                    prior = row
                    offset += stride
                del data[:offset]
            elif kind == b"IEND":
                assert not data and decoder.eof and not decoder.unused_data and not f.read(1)
                break


def verify(path, w, h, waves):
    digest = hashlib.sha256()
    x = np.arange(w, dtype=np.float32)
    count = 0
    partial = 0
    text = 0
    for y, row in enumerate(rows(path,w,h)):
        digest.update(row)
        count += 1
        partial += np.count_nonzero((row[:,3]>0) & (row[:,3]<255))
        if waves:
            # Эталон без тайлов. Сторона клетки 97, период 413, выборка между соседями.
            f = np.float32
            shift = f(math.sin(float(f(y)/f(413))*math.tau))*f(.31)*f(w)*f(.2)
            u = np.clip(x+shift,0,w-1)
            left = u.astype(np.int32)
            a = (((left//97 + y//97) % 2)*128).astype(np.float32)
            b = (((np.minimum(left+1,w-1)//97 + y//97) % 2)*128).astype(np.float32)
            alpha = np.floor(a+(b-a)*(u-left.astype(np.float32))+.5).astype(np.uint8)
            rgb = np.where(alpha==0,0,255).astype(np.uint8)
            wrong = (row[:,3]!=alpha) | (row[:,:3]!=rgb[:,None]).any(axis=1)
            if wrong.any():
                i = np.flatnonzero(wrong)[0]
                raise AssertionError((i,y,row[i],rgb[i],alpha[i]))
        else:
            # Контрольные области не пересекают соседние слои.
            assert not row[:400].any(), y
            assert np.all(row[2600:,3]==255) and np.all(row[2600:,1]==(x[2600:].astype(int)%256)), y
            assert np.all(row[2600:,2]==y%256) and not row[2600:,0].any(), y
            if y < 100:
                assert np.all(row[500:2500] == (255,0,0,128)), y
            if y == 940:
                assert row[1500,3] == 168  # ветвь Screen после маски и opacity
            if y == 1200:
                assert np.all(row[[1000,1755],3] == 178)  # обе копии PNG
            if y in (720,2280):
                assert row[1500,3] == 228  # центры мазков
            if y in (820,2380):
                assert np.all(row[[735,1245],3] == 197)
            if y in (620,2180):
                assert np.all(row[[1755,2265],3] == 197)
            if 1300 <= y < 1700:
                text += np.count_nonzero((row[800:2200] == 255).all(axis=1))
    assert count == h and partial > 0
    if not waves:
        assert text > 1000, text
    print(path.name, w*h, "partial", partial, "RGBA SHA256", digest.hexdigest())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Запускать без -O")
    folder = Path(sys.argv[1])
    verify(folder/"mixed.png",3000,3000,False)
    verify(folder/"large.png",8193,5859,True)
