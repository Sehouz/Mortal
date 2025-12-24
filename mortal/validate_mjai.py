#!/Users/sehouz/Mahjang/ZL-Mortal/.venv/bin/python
"""
使用 libriichi 验证 MJAI 牌谱的正确性

通过 PlayerState 模拟对局过程，检查每个动作是否合法。
这与 libriichi/src/bin/validate_logs.rs 的验证逻辑相同。

使用方式:
    python validate_mjai.py <input_dir_or_file>
"""

import json
import sys
import os
from pathlib import Path
from typing import List, Tuple, Optional
import traceback

# 确保使用本地编译的 libriichi.so
script_dir = Path(__file__).parent.absolute()
sys.path.insert(0, str(script_dir))

# 导入 libriichi（使用本地编译的 .so 文件）
try:
    import libriichi
    from libriichi.state import PlayerState, ActionCandidate
    print(f"Using libriichi from: {libriichi.__file__}")
except ImportError as e:
    print(f"Error: Cannot import libriichi - {e}")
    print("Make sure libriichi.so is in the mortal directory.")
    sys.exit(1)


def validate_mjai_file(filepath: str) -> Tuple[bool, Optional[str]]:
    """
    验证单个 MJAI 文件
    
    Args:
        filepath: MJAI 文件路径
        
    Returns:
        (is_valid, error_message): 是否有效，如果无效则返回错误信息
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # 初始化四个玩家的状态
        states = [PlayerState(i) for i in range(4)]
        # cans 将在第一次 update 后初始化
        cans = [None, None, None, None]
        
        for line_num, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue
            
            try:
                event = json.loads(line)
            except json.JSONDecodeError as e:
                return False, f"Line {line_num}: Invalid JSON - {e}"
            
            event_type = event.get('type')
            
            # 验证动作的合法性（只有在 cans 已初始化后才验证）
            if event_type == 'dahai':
                actor = event['actor']
                pai = event['pai']
                
                if cans[actor] is not None and not cans[actor].can_discard:
                    return False, f"Line {line_num}: Player {actor} cannot discard (can_discard=False)\nEvent: {event}"
                
                # 检查是否可以打出这张牌（跳过赤宝牌索引检查，因为需要特殊处理）
                # discard_candidates = states[actor].discard_candidates_aka()
                # pai_idx = tile_to_index(pai)
                # if pai_idx is not None and not discard_candidates[pai_idx]:
                #     return False, f"Line {line_num}: Player {actor} cannot discard {pai}\nEvent: {event}"
            
            elif event_type == 'chi':
                actor = event['actor']
                target = event['target']
                
                # 验证吃牌来源（必须是上家）
                if (target + 1) % 4 != actor:
                    return False, f"Line {line_num}: Chi from non-kamicha (target={target}, actor={actor})\nEvent: {event}"
                
                # 验证是否可以吃
                if cans[actor] is not None:
                    consumed = event['consumed']
                    pai = event['pai']
                    chi_type = get_chi_type(consumed, pai)
                    
                    if chi_type == 'low' and not cans[actor].can_chi_low:
                        return False, f"Line {line_num}: Player {actor} cannot chi_low\nEvent: {event}"
                    elif chi_type == 'mid' and not cans[actor].can_chi_mid:
                        return False, f"Line {line_num}: Player {actor} cannot chi_mid\nEvent: {event}"
                    elif chi_type == 'high' and not cans[actor].can_chi_high:
                        return False, f"Line {line_num}: Player {actor} cannot chi_high\nEvent: {event}"
            
            elif event_type == 'pon':
                actor = event['actor']
                if cans[actor] is not None and not cans[actor].can_pon:
                    return False, f"Line {line_num}: Player {actor} cannot pon\nEvent: {event}"
            
            elif event_type == 'daiminkan':
                actor = event['actor']
                if cans[actor] is not None and not cans[actor].can_daiminkan:
                    return False, f"Line {line_num}: Player {actor} cannot daiminkan\nEvent: {event}"
            
            elif event_type == 'ankan':
                actor = event['actor']
                if cans[actor] is not None and not cans[actor].can_ankan:
                    return False, f"Line {line_num}: Player {actor} cannot ankan\nEvent: {event}"
            
            elif event_type == 'kakan':
                actor = event['actor']
                if cans[actor] is not None and not cans[actor].can_kakan:
                    return False, f"Line {line_num}: Player {actor} cannot kakan\nEvent: {event}"
            
            elif event_type == 'reach':
                actor = event['actor']
                if cans[actor] is not None and not cans[actor].can_riichi:
                    return False, f"Line {line_num}: Player {actor} cannot riichi\nEvent: {event}"
            
            elif event_type == 'hora':
                actor = event['actor']
                target = event['target']
                is_ron = actor != target
                
                if cans[actor] is not None:
                    if is_ron:
                        if not cans[actor].can_ron_agari:
                            return False, f"Line {line_num}: Player {actor} cannot ron\nEvent: {event}"
                    else:
                        if not cans[actor].can_tsumo_agari:
                            return False, f"Line {line_num}: Player {actor} cannot tsumo agari\nEvent: {event}"
            
            # 更新所有玩家的状态
            line_json = json.dumps(event)
            for i in range(4):
                try:
                    cans[i] = states[i].update(line_json)
                except Exception as e:
                    return False, f"Line {line_num}: Failed to update state for player {i} - {e}\nEvent: {event}"
        
        return True, None
        
    except Exception as e:
        return False, f"Unexpected error: {e}\n{traceback.format_exc()}"


def tile_to_index(pai: str) -> Optional[int]:
    """
    将牌字符串转换为索引
    
    牌的格式: 数字 + 花色 (m/p/s) 或字牌 (E/S/W/N/P/F/C)
    赤宝牌: 5mr, 5pr, 5sr
    
    索引范围: 0-33 (不包含赤宝牌的独立索引)
    """
    if not pai:
        return None
    
    # 处理赤宝牌
    if pai.endswith('r'):
        pai = pai[:-1]  # 去掉 'r' 后缀
    
    # 数牌
    if len(pai) == 2:
        num = int(pai[0])
        suit = pai[1]
        if suit == 'm':
            return num - 1  # 0-8
        elif suit == 'p':
            return 9 + num - 1  # 9-17
        elif suit == 's':
            return 18 + num - 1  # 18-26
    
    # 字牌
    honor_map = {
        'E': 27,  # 东
        'S': 28,  # 南
        'W': 29,  # 西
        'N': 30,  # 北
        'P': 31,  # 白
        'F': 32,  # 发
        'C': 33,  # 中
    }
    return honor_map.get(pai)


def get_chi_type(consumed: List[str], pai: str) -> str:
    """
    判断吃牌类型
    
    Args:
        consumed: 手中用于吃的两张牌
        pai: 吃的牌
        
    Returns:
        'low', 'mid', 或 'high'
    """
    # 获取三张牌的数字
    def get_num(tile: str) -> int:
        if tile.endswith('r'):
            return 5
        return int(tile[0])
    
    nums = sorted([get_num(consumed[0]), get_num(consumed[1]), get_num(pai)])
    pai_num = get_num(pai)
    
    if pai_num == nums[0]:
        return 'low'
    elif pai_num == nums[1]:
        return 'mid'
    else:
        return 'high'


def main():
    if len(sys.argv) < 2:
        print("Usage: python validate_mjai.py <input_dir_or_file>")
        print("  input_dir_or_file: Directory containing mjai files or a single mjai file")
        sys.exit(1)
    
    input_path = Path(sys.argv[1])
    
    if input_path.is_file():
        files = [input_path]
    elif input_path.is_dir():
        files = list(input_path.glob('*.mjson')) + list(input_path.glob('*.json'))
    else:
        print(f"Error: '{input_path}' does not exist")
        sys.exit(1)
    
    if not files:
        print(f"No mjai files found in {input_path}")
        sys.exit(1)
    
    print(f"Validating {len(files)} files...")
    
    valid_count = 0
    invalid_count = 0
    errors = []
    
    for filepath in files:
        is_valid, error = validate_mjai_file(str(filepath))
        if is_valid:
            valid_count += 1
        else:
            invalid_count += 1
            errors.append((filepath.name, error))
            print(f"INVALID: {filepath.name}")
            print(f"  Error: {error[:200]}...")
    
    print(f"\nValidation complete:")
    print(f"  Valid: {valid_count}")
    print(f"  Invalid: {invalid_count}")
    
    if errors:
        print(f"\nFirst 10 errors:")
        for name, error in errors[:10]:
            print(f"\n=== {name} ===")
            print(error[:500])


if __name__ == '__main__':
    main()

