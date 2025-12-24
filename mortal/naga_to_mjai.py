#!/usr/bin/env python3
"""
Naga HTML 牌谱转换为 MJAI JSONL 格式

通过模拟对局过程将 naga 的牌谱数据转换为 mjai 格式。
naga 数据嵌入在 HTML 的 script 标签中，以 JavaScript 变量形式存储。

使用方式:
    python naga_to_mjai.py <input_dir> <output_dir>
    
    input_dir: 包含 naga HTML 文件的目录
    output_dir: 输出 mjai jsonl 文件的目录
"""

import json
import re
import os
import sys
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path


# ============================================================================
# HTML 解析模块
# ============================================================================

def parse_naga_html(html_content: str) -> Tuple[List[List[Dict]], Dict]:
    """
    从 naga HTML 文件中提取 pred 和 playerInfo 数据
    
    Args:
        html_content: HTML 文件内容
        
    Returns:
        (pred_data, player_info): pred 数据列表和玩家信息字典
    """
    # 提取 pred 数据
    pred_start = html_content.find('const pred = ') + len('const pred = ')
    if pred_start == len('const pred = ') - 1:
        raise ValueError("Cannot find 'const pred' in HTML")
    
    # 找到第一行的结尾
    first_line_end = html_content.find('\n', pred_start)
    pred_str = html_content[pred_start:first_line_end].rstrip(';')
    
    try:
        pred_data = json.loads(pred_str)
    except json.JSONDecodeError as e:
        raise ValueError(f"Failed to parse pred data: {e}")
    
    # 提取 playerInfo 数据
    player_info_match = re.search(
        r"const playerInfo = (\{.*?\})",
        html_content,
        re.DOTALL
    )
    
    if player_info_match:
        player_info_str = player_info_match.group(1)
        # 将单引号替换为双引号以便 JSON 解析
        player_info_str = player_info_str.replace("'", '"')
        try:
            player_info = json.loads(player_info_str)
        except json.JSONDecodeError:
            player_info = {'name': ['Player0', 'Player1', 'Player2', 'Player3']}
    else:
        player_info = {'name': ['Player0', 'Player1', 'Player2', 'Player3']}
    
    return pred_data, player_info


# ============================================================================
# 事件转换模块
# ============================================================================

def convert_start_game(player_info: Dict) -> Dict:
    """生成 start_game 事件"""
    return {
        "type": "start_game",
        "names": player_info.get('name', ['Player0', 'Player1', 'Player2', 'Player3']),
        "kyoku_first": 0,
        "aka_flag": True
    }


def convert_start_kyoku(naga_msg: Dict) -> Dict:
    """
    转换 start_kyoku 事件
    
    naga 格式包含额外字段，需要过滤为 mjai 格式
    """
    return {
        "type": "start_kyoku",
        "bakaze": naga_msg["bakaze"],
        "dora_marker": naga_msg["dora_marker"],
        "kyoku": naga_msg["kyoku"],
        "honba": naga_msg["honba"],
        "kyotaku": naga_msg["kyotaku"],
        "oya": naga_msg["oya"],
        "scores": naga_msg["scores"],
        "tehais": naga_msg["tehais"]
    }


def convert_tsumo(naga_msg: Dict) -> Dict:
    """转换 tsumo 事件"""
    return {
        "type": "tsumo",
        "actor": naga_msg["actor"],
        "pai": naga_msg["pai"]
    }


def convert_dahai(actor: int, pai: str, tsumogiri: bool) -> Dict:
    """生成 dahai 事件"""
    return {
        "type": "dahai",
        "actor": actor,
        "pai": pai,
        "tsumogiri": tsumogiri
    }


def convert_pon(naga_msg: Dict) -> Dict:
    """转换 pon 事件"""
    return {
        "type": "pon",
        "actor": naga_msg["actor"],
        "target": naga_msg["target"],
        "pai": naga_msg["pai"],
        "consumed": naga_msg["consumed"]
    }


def convert_chi(naga_msg: Dict) -> Dict:
    """转换 chi 事件"""
    return {
        "type": "chi",
        "actor": naga_msg["actor"],
        "target": naga_msg["target"],
        "pai": naga_msg["pai"],
        "consumed": naga_msg["consumed"]
    }


def convert_ankan(naga_msg: Dict) -> Dict:
    """转换 ankan 事件"""
    return {
        "type": "ankan",
        "actor": naga_msg["actor"],
        "consumed": naga_msg["consumed"]
    }


def convert_kakan(naga_msg: Dict) -> Dict:
    """转换 kakan 事件"""
    return {
        "type": "kakan",
        "actor": naga_msg["actor"],
        "pai": naga_msg["pai"],
        "consumed": naga_msg["consumed"]
    }


def convert_daiminkan(naga_msg: Dict) -> Dict:
    """转换 daiminkan 事件"""
    return {
        "type": "daiminkan",
        "actor": naga_msg["actor"],
        "target": naga_msg["target"],
        "pai": naga_msg["pai"],
        "consumed": naga_msg["consumed"]
    }


def convert_reach(naga_msg: Dict) -> Dict:
    """转换 reach 事件"""
    return {
        "type": "reach",
        "actor": naga_msg["actor"]
    }


def convert_reach_accepted(naga_msg: Dict) -> Dict:
    """转换 reach_accepted 事件"""
    return {
        "type": "reach_accepted",
        "actor": naga_msg["actor"]
    }


def convert_dora(naga_msg: Dict) -> Dict:
    """转换 dora 事件"""
    return {
        "type": "dora",
        "dora_marker": naga_msg["dora_marker"]
    }


def convert_hora(end_msg: Dict) -> Dict:
    """
    从 end_msgs 中的 hora 转换为 mjai hora 事件
    """
    result = {
        "type": "hora",
        "actor": end_msg["actor"],
        "target": end_msg["target"],
        "deltas": end_msg["deltas"]
    }
    
    # 处理 ura_markers
    if "uradora_markers" in end_msg:
        ura_markers = end_msg["uradora_markers"]
        # naga 中 uradora_markers 可能是数字列表（牌的索引）或空列表
        # 如果是数字，需要转换；如果是字符串列表则直接使用
        if ura_markers and isinstance(ura_markers[0], int):
            # 数字索引，无法直接转换，使用空列表
            result["ura_markers"] = []
        else:
            result["ura_markers"] = ura_markers if ura_markers else []
    else:
        result["ura_markers"] = []
    
    return result


def convert_ryukyoku(end_msg: Dict) -> Dict:
    """从 end_msgs 中的 ryukyoku 转换为 mjai ryukyoku 事件"""
    return {
        "type": "ryukyoku",
        "deltas": end_msg["deltas"]
    }


def convert_end_kyoku() -> Dict:
    """生成 end_kyoku 事件"""
    return {"type": "end_kyoku"}


def convert_end_game() -> Dict:
    """生成 end_game 事件"""
    return {"type": "end_game"}


# ============================================================================
# 主转换逻辑
# ============================================================================

def convert_kyoku(kyoku_events: List[Dict], end_msgs: List[Dict]) -> List[Dict]:
    """
    转换一局的所有事件
    
    通过模拟对局过程，将 naga 事件序列转换为 mjai 事件序列
    
    naga 格式特点：
    - tsumo 事件包含 real_dahai 字段，但后面还有单独的 dahai 事件
    - 副露事件（pon/chi）包含 real_dahai，但后面也有单独的 dahai 事件
    - 因此我们只需要处理显式的事件，不需要从 real_dahai 生成 dahai
    
    Args:
        kyoku_events: 一局的 naga 事件列表
        end_msgs: 该局的结束消息列表
        
    Returns:
        mjai 事件列表
    """
    mjai_events = []
    
    for i, event in enumerate(kyoku_events):
        msg = event['info']['msg']
        msg_type = msg['type']
        
        if msg_type == 'start_kyoku':
            mjai_events.append(convert_start_kyoku(msg))
            
        elif msg_type == 'tsumo':
            mjai_events.append(convert_tsumo(msg))
                
        elif msg_type == 'dahai':
            mjai_events.append(convert_dahai(msg['actor'], msg['pai'], msg.get('tsumogiri', False)))
            
        elif msg_type == 'pon':
            mjai_events.append(convert_pon(msg))
                
        elif msg_type == 'chi':
            mjai_events.append(convert_chi(msg))
                
        elif msg_type == 'ankan':
            mjai_events.append(convert_ankan(msg))
            
        elif msg_type == 'kakan':
            mjai_events.append(convert_kakan(msg))
            
        elif msg_type == 'daiminkan':
            mjai_events.append(convert_daiminkan(msg))
            
        elif msg_type == 'reach':
            mjai_events.append(convert_reach(msg))
            
        elif msg_type == 'reach_accepted':
            mjai_events.append(convert_reach_accepted(msg))
            
        elif msg_type == 'dora':
            mjai_events.append(convert_dora(msg))
    
    # 处理结束消息
    for end_msg in end_msgs:
        end_type = end_msg['type']
        if end_type == 'hora':
            mjai_events.append(convert_hora(end_msg))
        elif end_type == 'ryukyoku':
            mjai_events.append(convert_ryukyoku(end_msg))
    
    # 添加 end_kyoku
    mjai_events.append(convert_end_kyoku())
    
    return mjai_events


def convert_naga_to_mjai(pred_data: List[List[Dict]], player_info: Dict) -> List[Dict]:
    """
    将完整的 naga 牌谱转换为 mjai 格式
    
    Args:
        pred_data: naga pred 数据（按局组织的事件列表）
        player_info: 玩家信息
        
    Returns:
        mjai 事件列表
    """
    mjai_events = []
    
    # 添加 start_game
    mjai_events.append(convert_start_game(player_info))
    
    # 处理每一局
    for kyoku_events in pred_data:
        if not kyoku_events:
            continue
            
        # 从第一个事件（start_kyoku）获取 end_msgs
        first_event = kyoku_events[0]
        end_msgs = first_event['info']['msg'].get('end_msgs', [])
        
        # 转换该局的所有事件
        kyoku_mjai_events = convert_kyoku(kyoku_events, end_msgs)
        mjai_events.extend(kyoku_mjai_events)
    
    # 添加 end_game
    mjai_events.append(convert_end_game())
    
    return mjai_events


def convert_file(input_path: str, output_path: str) -> bool:
    """
    转换单个文件
    
    Args:
        input_path: 输入 HTML 文件路径
        output_path: 输出 MJAI 文件路径
        
    Returns:
        是否成功
    """
    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        
        pred_data, player_info = parse_naga_html(html_content)
        mjai_events = convert_naga_to_mjai(pred_data, player_info)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            for event in mjai_events:
                f.write(json.dumps(event, ensure_ascii=False) + '\n')
        
        return True
        
    except Exception as e:
        print(f"Error converting {input_path}: {e}")
        return False


def main():
    if len(sys.argv) != 3:
        print("Usage: python naga_to_mjai.py <input_dir> <output_dir>")
        print("  input_dir: Directory containing naga HTML files")
        print("  output_dir: Directory for output mjai jsonl files")
        sys.exit(1)
    
    input_dir = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])
    
    if not input_dir.exists():
        print(f"Error: Input directory '{input_dir}' does not exist")
        sys.exit(1)
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 获取所有 HTML 文件
    html_files = list(input_dir.glob('*.html'))
    
    if not html_files:
        print(f"No HTML files found in {input_dir}")
        sys.exit(1)
    
    print(f"Found {len(html_files)} HTML files to convert")
    
    success_count = 0
    fail_count = 0
    
    for html_file in html_files:
        output_file = output_dir / (html_file.stem + '.mjson')
        
        if convert_file(str(html_file), str(output_file)):
            success_count += 1
            print(f"Converted: {html_file.name}")
        else:
            fail_count += 1
    
    print(f"\nConversion complete: {success_count} succeeded, {fail_count} failed")


if __name__ == '__main__':
    main()

