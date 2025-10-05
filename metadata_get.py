import csv
import json
import os
import time
import requests

#用这个可以爬取到原始的元数据，可以自己解析需要的内容

# ———————— 配置区域 ————————
CSV_FILE      = r'D:\研一\研究方向\东大街点.cvs'  # 源 CSV，每行：FID,lon,lat
SID_OUTPUT    = 'sid_list.txt'                         # 输出：每行 FID,sid
META_INPUT    = SID_OUTPUT                             # metadata 阶段输入
META_OUTPUT   = 'metadata.jsonl'                      # 输出 metadata，每行一个 JSON
SLEEP_SEC     = 0.1                                    # 请求间隔，防止封

AK = 'qSKYSBW'  # 百度地图 API Key


def wgs2bd09mc(wgs_x: float, wgs_y: float):
    """将 WGS84 坐标转换为百度墨卡托坐标（bd09mc）。"""
    url = 'http://api.map.baidu.com/geoconv/v1/'
    params = {
        'coords': f"{wgs_x},{wgs_y}",
        'from': 1,
        'to': 6,
        'output': 'json',
        'ak': AK
    }
    resp = requests.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()
    if data.get('status') == 0 and data.get('result'):
        return data['result'][0]['x'], data['result'][0]['y']
    else:
        raise ValueError(f"坐标转换失败: {data}")


def get_panoid(x: float, y: float, udt: str) -> str:

    url = f"https://mapsv0.bdimg.com/?qt=qsdata&x={x}&y={y}&udt={udt}"
    resp = requests.get(url, timeout=5)
    resp.raise_for_status()
    data = resp.json()

    # 1) 拿到 content，可能是 dict，也可能是 list
    content = data.get('content')
    if not content:
        raise ValueError(f"获取 pano id 失败: {data}")

    # 2) 统一为列表处理
    if isinstance(content, dict):
        items = [content]
    else:
        items = content

    # 3) 取第一个元素里的 id
    sid = items[0].get('id')
    if not sid:
        raise ValueError(f"获取 pano id 失败: {data}")

    return sid


def extract_sids_from_csv(csv_path: str, output_path: str):
    """
    读取 CSV，转换坐标，获取 sid，并输出到文本文件。
    文本文件每行: FID,sid
    """
    udt = time.strftime("%Y_%m_%d")
    with open(csv_path, 'r', encoding='utf-8') as fin, \
         open(output_path, 'w', encoding='utf-8') as fout:
        reader = csv.DictReader(fin)
        for idx, row in enumerate(reader, start=1):
            fid = row.get('FID') or row.get('fid')
            lon = float(row['lon'])
            lat = float(row['lat'])
            try:
                x, y = wgs2bd09mc(lon, lat)
                sid = get_panoid(x, y, udt)
                fout.write(f"{fid},{sid}\n")
                print(f"✅ [{idx}] FID={fid} sid={sid}")
            except Exception as e:
                print(f"❌ [{idx}] FID={fid} 处理失败: {e}")
            time.sleep(SLEEP_SEC)


def fetch_metadata(sid: str) -> dict:
    """根据 sid 请求街景元数据。"""
    url = f'https://mapsv0.bdimg.com/?qt=sdata&sid={sid}'
    resp = requests.get(url, timeout=5)
    resp.raise_for_status()
    return resp.json()


def process_metadata(input_path: str, output_path: str):
    """
    读取 input_path，每行 FID,sid，
    请求 metadata 后输出 JSONL，每行包含 fid 和 metadata。
    """
    out_dir = os.path.dirname(output_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    with open(input_path, 'r', encoding='utf-8') as fin, \
         open(output_path, 'w', encoding='utf-8') as fout:
        for idx, line in enumerate(fin, start=1):
            parts = line.strip().split(',')
            if len(parts) < 2:
                print(f'⚠️ 略过无法解析的行：{line.strip()}')
                continue

            fid, sid = parts[0], parts[1]
            try:
                data = fetch_metadata(sid)
            except Exception as e:
                print(f'❌ [{idx}] sid={sid} 请求失败：{e}')
                continue

            record = {
                'fid': fid,
                'sid': sid,
                'metadata': data
            }
            fout.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f'✅ [{idx}] sid={sid} → 字段：{list(data.keys())}')
            time.sleep(SLEEP_SEC)


if __name__ == '__main__':
    print("--- 开始提取 SID 阶段 ---")
    extract_sids_from_csv(CSV_FILE, SID_OUTPUT)
    print("--- 开始获取元数据阶段 ---")
    process_metadata(META_INPUT, META_OUTPUT)
    print("=== 全部完成 ===")

