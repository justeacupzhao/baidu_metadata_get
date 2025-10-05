import csv
import json
import os
import time
import requests

#用这个可以直接获得含有角度信息的csv文件#

# ———————— 配置区域 ————————
# 输入输出文件路径
#CSV_FILE = r"D:\研一\研究方向\广济街-北大街.csv" # 源 CSV，每行：FID,lon,lat
CSV_FILE = r"D:\研一\研究方向\广济街-南大街\WGS84_coordinates.csv"
SID_OUTPUT = 'sid_list.txt'  # 中间文件，保存sid列表
META_OUTPUT = 'metadata.jsonl'  # 中间文件，保存元数据
HEADING_CSV = 'heading_test.csv'  # 最终输出文件，含heading信息

# 请求配置
AK = 'qSKYSBW'  # 百度地图 API Key
SLEEP_SEC = 0.3  # 请求间隔，防止封

# 是否保存中间文件
SAVE_TEMP_FILES = False  # 设为False则只保留最终的heading.csv


# ——————————————————————————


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
    """根据坐标获取全景ID。"""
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


def fetch_metadata(sid: str) -> dict:
    """根据 sid 请求街景元数据。"""
    url = f'https://mapsv0.bdimg.com/?qt=sdata&sid={sid}'
    resp = requests.get(url, timeout=5)
    resp.raise_for_status()
    return resp.json()


def extract_sids_from_csv(csv_path: str, output_path: str):
    """
    读取 CSV，转换坐标，获取 sid，并输出到文本文件。
    文本文件每行: FID,sid
    """
    # 确保输出目录存在
    out_dir = os.path.dirname(output_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # 记录成功获取sid的数量
    success_count = 0
    total_count = 0

    udt = time.strftime("%Y_%m_%d")
    with open(csv_path, 'r', encoding='utf-8') as fin, \
            open(output_path, 'w', encoding='utf-8') as fout:
        reader = csv.DictReader(fin)
        for idx, row in enumerate(reader, start=1):
            total_count += 1
            fid = row.get('FID') or row.get('fid')
            try:
                lon = float(row['lon'])
                lat = float(row['lat'])
                x, y = wgs2bd09mc(lon, lat)
                sid = get_panoid(x, y, udt)
                fout.write(f"{fid},{sid}\n")
                success_count += 1
                print(f"✅ [{idx}] FID={fid} sid={sid}")
            except Exception as e:
                print(f"❌ [{idx}] FID={fid} 处理失败: {e}")
            time.sleep(SLEEP_SEC)

    print(f"共处理 {total_count} 个坐标点，成功获取 {success_count} 个sid")
    return success_count > 0


def process_metadata(input_path: str, output_path: str):
    """
    读取 input_path，每行 FID,sid，
    请求 metadata 后输出 JSONL，每行包含 fid、sid 和 metadata。
    """
    # 确保输出目录存在
    out_dir = os.path.dirname(output_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # 统计处理情况
    success_count = 0
    total_count = 0

    with open(input_path, 'r', encoding='utf-8') as fin, \
            open(output_path, 'w', encoding='utf-8') as fout:
        for idx, line in enumerate(fin, start=1):
            total_count += 1
            parts = line.strip().split(',')
            if len(parts) < 2:
                print(f'⚠️ 略过无法解析的行：{line.strip()}')
                continue

            fid, sid = parts[0], parts[1]
            try:
                data = fetch_metadata(sid)
                record = {
                    'fid': fid,
                    'sid': sid,
                    'metadata': data
                }
                fout.write(json.dumps(record, ensure_ascii=False) + "\n")
                success_count += 1
                print(f'✅ [{idx}] sid={sid} → 获取元数据成功')
            except Exception as e:
                print(f'❌ [{idx}] sid={sid} 请求失败：{e}')
            time.sleep(SLEEP_SEC)

    print(f"共处理 {total_count} 个全景点，成功获取 {success_count} 个元数据")
    return success_count > 0


def jsonl_to_csv(input_path: str, output_path: str):
    """
    读取元数据JSONL文件，提取Heading和MoveDir信息，保存为CSV。
    """
    # 确保输出目录存在
    out_dir = os.path.dirname(output_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # 统计处理情况
    success_count = 0
    total_count = 0

    with open(input_path, 'r', encoding='utf-8') as fin, \
            open(output_path, 'w', encoding='utf-8', newline='') as fout:

        writer = csv.writer(fout)
        writer.writerow(['fid', 'sid', 'Heading', 'MoveDir'])

        for idx, line in enumerate(fin, start=1):
            total_count += 1
            if not (line := line.strip()):
                continue

            try:
                obj = json.loads(line)
                fid = obj.get('fid', '')
                sid = obj.get('sid', '')
                content = obj.get('metadata', {}).get('content', [])

                # 默认值为空
                heading = ''
                movedir = ''

                if content:
                    # 获取 content 列表中的第一个元素
                    metadata = content[0]
                    heading = metadata.get('Heading', '')
                    movedir = metadata.get('MoveDir', '')

                writer.writerow([fid, sid, heading, movedir])
                success_count += 1
                print(f'✅ 行 {idx} → fid={fid}, sid={sid}, Heading={heading}, MoveDir={movedir}')
            except json.JSONDecodeError as e:
                print(f'⚠️ 第 {idx} 行 JSON 解析失败：{e}')
            except Exception as e:
                print(f'❌ 第 {idx} 行处理失败：{e}')

    print(f"共处理 {total_count} 个元数据记录，成功提取 {success_count} 个Heading信息")
    return success_count > 0


def clean_temp_files():
    """清理临时文件"""
    try:
        if os.path.exists(SID_OUTPUT):
            os.remove(SID_OUTPUT)
            print(f"已删除临时文件：{SID_OUTPUT}")
        if os.path.exists(META_OUTPUT):
            os.remove(META_OUTPUT)
            print(f"已删除临时文件：{META_OUTPUT}")
    except Exception as e:
        print(f"清理临时文件失败：{e}")


def main():
    print("=== 百度街景方向数据提取工具 ===")

    # 确保输入文件存在
    if not os.path.exists(CSV_FILE):
        print(f"❌ 输入文件不存在：{CSV_FILE}")
        return

    try:
        print("\n--- 步骤1: 提取坐标点SID ---")
        if not extract_sids_from_csv(CSV_FILE, SID_OUTPUT):
            print("❌ 未能成功获取SID，终止处理")
            return

        print("\n--- 步骤2: 获取街景元数据 ---")
        if not process_metadata(SID_OUTPUT, META_OUTPUT):
            print("❌ 未能成功获取元数据，终止处理")
            return

        print("\n--- 步骤3: 提取Heading信息 ---")
        if not jsonl_to_csv(META_OUTPUT, HEADING_CSV):
            print("❌ 未能成功提取Heading信息，终止处理")
            return

        print(f"\n✅ 全部处理完成！结果已保存到：{HEADING_CSV}")

        # 清理临时文件
        if not SAVE_TEMP_FILES:
            clean_temp_files()

    except Exception as e:
        print(f"❌ 处理过程中出错：{e}")


if __name__ == '__main__':
    main()
