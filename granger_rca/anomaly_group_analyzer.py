#!/usr/bin/env python3
"""
이상 그룹별 상세 분석 및 시각화
- 연속된 이상을 하나의 그룹으로 처리
- 각 그룹마다 개별 리포트 및 그래프 생성
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from matplotlib.patches import Rectangle
import warnings
warnings.filterwarnings('ignore')

# 한글 폰트 설정
plt.rcParams['font.family'] = 'Malgun Gothic'
plt.rcParams['axes.unicode_minus'] = False


def group_consecutive_anomalies(anomaly_indices, max_gap=3):
    """
    연속된 이상을 그룹으로 묶기
    
    Args:
        anomaly_indices: 이상 인덱스 리스트
        max_gap: 최대 간격 (분). 이 간격 이내면 같은 그룹
        
    Returns:
        groups: 그룹 리스트 [[idx1, idx2, ...], [idx3, idx4, ...], ...]
    """
    if len(anomaly_indices) == 0:
        return []
    
    groups = []
    current_group = [anomaly_indices[0]]
    
    for i in range(1, len(anomaly_indices)):
        # 이전 인덱스와의 간격
        gap = anomaly_indices[i] - anomaly_indices[i-1]
        
        if gap <= max_gap:
            # 같은 그룹
            current_group.append(anomaly_indices[i])
        else:
            # 새 그룹 시작
            groups.append(current_group)
            current_group = [anomaly_indices[i]]
    
    # 마지막 그룹 추가
    groups.append(current_group)
    
    return groups


def analyze_single_anomaly_group(
    group_idx,
    group_indices,
    data,
    datetime_series,
    grca,
    output_dir,
    context_window=50
):
    """
    단일 이상 그룹 상세 분석
    
    Args:
        group_idx: 그룹 번호
        group_indices: 이상 인덱스 리스트
        data: 전체 데이터
        datetime_series: 날짜시간 Series
        grca: GrangerRCA 객체
        output_dir: 출력 폴더
        context_window: 전후 맥락 윈도우 크기
    """
    print(f"\n{'='*60}")
    print(f"이상 그룹 #{group_idx} 상세 분석")
    print(f"{'='*60}")
    
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    duration = len(group_indices)
    
    # 시간 정보
    start_time = datetime_series.iloc[start_idx]
    end_time = datetime_series.iloc[end_idx]
    
    print(f"시작: {start_time}")
    print(f"종료: {end_time}")
    print(f"지속: {duration}분")
    
    # 분석 윈도우 설정
    window_start = max(0, start_idx - context_window)
    window_end = min(len(data), end_idx + context_window)
    
    # 정상 구간 (이상 직전)
    normal_start = max(0, start_idx - 100)
    normal_end = start_idx
    
    if normal_end <= normal_start:
        print("⚠️ 정상 데이터 부족, 분석 생략")
        return None
    
    normal_data = data.iloc[normal_start:normal_end]
    normal_stats = {
        col: {
            'mean': normal_data[col].mean(),
            'std': normal_data[col].std()
        }
        for col in data.columns
    }
    
    # 타겟 변수 선택 (가장 변동이 큰 변수)
    anomaly_data = data.iloc[group_indices]
    z_scores = {}
    for col in data.columns:
        mean = normal_stats[col]['mean']
        std = normal_stats[col]['std']
        if std > 0:
            anom_mean = anomaly_data[col].mean()
            z_scores[col] = abs((anom_mean - mean) / std)
        else:
            z_scores[col] = 0
    
    target_var = max(z_scores, key=z_scores.get)
    target_z = z_scores[target_var]
    
    print(f"\n타겟 변수: {target_var}")
    print(f"Z-score: {target_z:.2f}")
    
    # 근본 원인 분석
    print("\n[근본 원인 분석]")
    try:
        causes = grca.find_root_causes_temporal(
            data, (start_idx, end_idx), target_var, top_k=5
        )
        
        if causes:
            for i, (var, score, lag) in enumerate(causes, 1):
                print(f"  {i}. {var:30s} 점수={score:.4f}, lag={lag}")
        else:
            print("  근본 원인을 찾지 못했습니다.")
            causes = []
    except Exception as e:
        print(f"  오류: {e}")
        causes = []
    
    # 시각화
    print("\n[시각화 생성 중...]")
    fig = create_anomaly_group_visualization(
        group_idx=group_idx,
        group_indices=group_indices,
        data=data,
        datetime_series=datetime_series,
        target_var=target_var,
        causes=causes,
        normal_stats=normal_stats,
        window_start=window_start,
        window_end=window_end
    )
    
    # 저장
    output_path = Path(output_dir) / f'anomaly_group_{group_idx:03d}.png'
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    print(f"✓ 그래프 저장: {output_path.name}")
    
    # 결과 반환
    result = {
        'group_idx': group_idx,
        'start_time': start_time,
        'end_time': end_time,
        'duration': duration,
        'start_idx': start_idx,
        'end_idx': end_idx,
        'target_var': target_var,
        'target_z_score': target_z,
        'causes': causes,
        'output_file': output_path.name
    }
    
    return result


def create_anomaly_group_visualization(
    group_idx,
    group_indices,
    data,
    datetime_series,
    target_var,
    causes,
    normal_stats,
    window_start,
    window_end
):
    """
    이상 그룹 시각화
    
    구성:
    1. 타겟 변수 시계열 (이상 구간 강조)
    2. 상위 3개 근본 원인 시계열
    3. 메트릭별 변화량 막대 그래프
    4. 인과관계 표
    """
    fig = plt.figure(figsize=(18, 12))
    gs = fig.add_gridspec(4, 2, hspace=0.3, wspace=0.3)
    
    start_idx = group_indices[0]
    end_idx = group_indices[-1]
    
    # 윈도우 데이터
    window_data = data.iloc[window_start:window_end]
    window_time = datetime_series.iloc[window_start:window_end]
    
    # ================================================
    # 1. 타겟 변수 시계열 (큰 그래프)
    # ================================================
    ax1 = fig.add_subplot(gs[0, :])
    
    ax1.plot(window_time, window_data[target_var], 
             linewidth=2, label=target_var, color='#2E86AB')
    
    # 정상 범위 (평균 ± 2σ)
    mean = normal_stats[target_var]['mean']
    std = normal_stats[target_var]['std']
    
    ax1.axhline(mean, color='green', linestyle='--', alpha=0.5, label='정상 평균')
    ax1.axhline(mean + 2*std, color='orange', linestyle=':', alpha=0.5, label='±2σ')
    ax1.axhline(mean - 2*std, color='orange', linestyle=':', alpha=0.5)
    
    # 이상 구간 강조
    anomaly_time = datetime_series.iloc[group_indices]
    anomaly_values = data.iloc[group_indices][target_var]
    ax1.scatter(anomaly_time, anomaly_values, 
                color='red', s=100, zorder=5, label='이상 시점', marker='x')
    
    # 이상 구간 배경
    ax1.axvspan(
        datetime_series.iloc[start_idx],
        datetime_series.iloc[end_idx],
        alpha=0.2, color='red', label='이상 구간'
    )
    
    ax1.set_title(
        f'이상 그룹 #{group_idx}: {target_var} 시계열\n'
        f'{datetime_series.iloc[start_idx]} ~ {datetime_series.iloc[end_idx]}',
        fontsize=14, fontweight='bold', pad=10
    )
    ax1.set_ylabel(target_var, fontsize=11)
    ax1.legend(loc='upper left', fontsize=9)
    ax1.grid(True, alpha=0.3)
    
    # ================================================
    # 2-4. 상위 3개 근본 원인 시계열
    # ================================================
    top_causes = causes[:3] if len(causes) >= 3 else causes
    
    for i, (cause_var, score, lag) in enumerate(top_causes):
        ax = fig.add_subplot(gs[i+1, 0])
        
        # 시계열
        ax.plot(window_time, window_data[cause_var], 
                linewidth=1.5, label=cause_var, color='#A23B72')
        
        # 정상 범위
        mean = normal_stats[cause_var]['mean']
        std = normal_stats[cause_var]['std']
        ax.axhline(mean, color='green', linestyle='--', alpha=0.3)
        ax.axhline(mean + 2*std, color='orange', linestyle=':', alpha=0.3)
        ax.axhline(mean - 2*std, color='orange', linestyle=':', alpha=0.3)
        
        # 이상 구간
        ax.axvspan(
            datetime_series.iloc[start_idx],
            datetime_series.iloc[end_idx],
            alpha=0.15, color='red'
        )
        
        # Lag 표시
        if lag > 0 and start_idx - lag >= 0:
            lag_time = datetime_series.iloc[start_idx - lag]
            ax.axvline(lag_time, color='purple', linestyle='--', 
                      alpha=0.5, label=f'Lag={lag}분 전')
        
        ax.set_title(
            f'#{i+1} 근본 원인: {cause_var} (점수={score:.2f}, lag={lag})',
            fontsize=11, fontweight='bold'
        )
        ax.set_ylabel(cause_var, fontsize=9)
        ax.legend(loc='upper left', fontsize=8)
        ax.grid(True, alpha=0.3)
        
        if i < 2:
            ax.set_xticklabels([])
    
    # ================================================
    # 5. 메트릭별 변화량 (막대 그래프)
    # ================================================
    ax5 = fig.add_subplot(gs[1:3, 1])
    
    # 이상 시점에서의 변화량 계산
    changes = {}
    for col in data.columns:
        mean = normal_stats[col]['mean']
        std = normal_stats[col]['std']
        anom_mean = data.iloc[group_indices][col].mean()
        
        if std > 0:
            changes[col] = (anom_mean - mean) / std
        else:
            changes[col] = 0
    
    # 상위 10개 (절대값 기준)
    sorted_changes = sorted(changes.items(), key=lambda x: abs(x[1]), reverse=True)[:10]
    
    metrics = [item[0] for item in sorted_changes]
    values = [item[1] for item in sorted_changes]
    colors = ['red' if v > 0 else 'blue' for v in values]
    
    bars = ax5.barh(range(len(metrics)), values, color=colors, alpha=0.7)
    ax5.set_yticks(range(len(metrics)))
    ax5.set_yticklabels(metrics, fontsize=9)
    ax5.set_xlabel('정규화된 변화량 (σ)', fontsize=10)
    ax5.set_title('메트릭별 변화량 (Top 10)', fontsize=11, fontweight='bold')
    ax5.axvline(0, color='black', linewidth=0.8)
    ax5.grid(True, alpha=0.3, axis='x')
    
    # 값 표시
    for i, (bar, val) in enumerate(zip(bars, values)):
        ax5.text(val, i, f' {val:.2f}', 
                va='center', fontsize=8,
                ha='left' if val > 0 else 'right')
    
    # ================================================
    # 6. 인과관계 표
    # ================================================
    ax6 = fig.add_subplot(gs[3, 1])
    ax6.axis('off')
    
    # 표 데이터
    if causes:
        table_data = []
        for i, (cause_var, score, lag) in enumerate(causes, 1):
            table_data.append([
                f'{i}',
                cause_var[:25],
                f'{score:.2f}',
                f'{lag}분'
            ])
        
        table = ax6.table(
            cellText=table_data,
            colLabels=['순위', '근본 원인', 'RCA 점수', '시간 지연'],
            cellLoc='left',
            loc='center',
            colWidths=[0.1, 0.5, 0.2, 0.2]
        )
        
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        table.scale(1, 2)
        
        # 헤더 스타일
        for i in range(4):
            table[(0, i)].set_facecolor('#4472C4')
            table[(0, i)].set_text_props(weight='bold', color='white')
        
        # 데이터 행 스타일
        for i in range(1, len(table_data) + 1):
            for j in range(4):
                if i % 2 == 0:
                    table[(i, j)].set_facecolor('#F0F0F0')
    else:
        ax6.text(0.5, 0.5, '근본 원인을 찾지 못했습니다.',
                ha='center', va='center', fontsize=11,
                transform=ax6.transAxes)
    
    ax6.set_title('근본 원인 상세', fontsize=11, fontweight='bold', pad=10)
    
    # 전체 제목
    fig.suptitle(
        f'이상 그룹 #{group_idx} 상세 분석 리포트',
        fontsize=16, fontweight='bold', y=0.98
    )
    
    return fig


def analyze_all_anomaly_groups(
    data,
    anomaly_indices,
    datetime_series,
    grca,
    output_dir='outputs',
    max_gap=3,
    context_window=50
):
    """
    모든 이상 그룹 분석
    
    Args:
        data: 전체 데이터
        anomaly_indices: 이상 인덱스 리스트
        datetime_series: 날짜시간 Series
        grca: GrangerRCA 객체
        output_dir: 출력 폴더
        max_gap: 그룹화 최대 간격 (분)
        context_window: 전후 맥락 윈도우
    """
    print("\n" + "="*70)
    print("모든 이상 그룹 상세 분석")
    print("="*70)
    
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)
    
    # 이상 그룹화
    groups = group_consecutive_anomalies(anomaly_indices, max_gap=max_gap)
    
    print(f"\n✓ 총 {len(groups)}개 이상 그룹 발견")
    print(f"✓ 연속 이상 간격: {max_gap}분 이내")
    
    # 그룹 요약
    print("\n[이상 그룹 요약]")
    for i, group in enumerate(groups, 1):
        duration = len(group)
        start_time = datetime_series.iloc[group[0]]
        print(f"  그룹 #{i:3d}: {start_time} ({duration}분)")
    
    # 각 그룹 분석
    print(f"\n[상세 분석 시작...]")
    results = []
    
    for i, group in enumerate(groups, 1):
        try:
            result = analyze_single_anomaly_group(
                group_idx=i,
                group_indices=group,
                data=data,
                datetime_series=datetime_series,
                grca=grca,
                output_dir=output_dir,
                context_window=context_window
            )
            
            if result:
                results.append(result)
        
        except Exception as e:
            print(f"\n⚠️ 그룹 #{i} 분석 실패: {e}")
            continue
    
    print(f"\n{'='*70}")
    print(f"분석 완료: {len(results)}/{len(groups)}개 그룹")
    print(f"결과 저장: {output_dir.resolve()}/")
    print("="*70)
    
    # 요약 리포트 생성
    create_summary_report(results, groups, datetime_series, output_dir)
    
    return results, groups


def create_summary_report(results, groups, datetime_series, output_dir):
    """
    전체 요약 리포트 생성
    """
    print("\n[요약 리포트 생성 중...]")
    
    report_path = output_dir / 'anomaly_groups_summary.txt'
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("="*70 + "\n")
        f.write("이상 그룹 분석 요약 리포트\n")
        f.write("="*70 + "\n\n")
        
        f.write(f"총 이상 그룹: {len(groups)}개\n")
        f.write(f"분석 성공: {len(results)}개\n\n")
        
        f.write("="*70 + "\n")
        f.write("그룹별 상세 정보\n")
        f.write("="*70 + "\n\n")
        
        for result in results:
            f.write(f"그룹 #{result['group_idx']}\n")
            f.write("-"*70 + "\n")
            f.write(f"  시작 시간: {result['start_time']}\n")
            f.write(f"  종료 시간: {result['end_time']}\n")
            f.write(f"  지속 시간: {result['duration']}분\n")
            f.write(f"  타겟 변수: {result['target_var']}\n")
            f.write(f"  Z-score: {result['target_z_score']:.2f}\n")
            f.write(f"  그래프: {result['output_file']}\n")
            
            f.write(f"\n  근본 원인 (Top 5):\n")
            if result['causes']:
                for i, (var, score, lag) in enumerate(result['causes'], 1):
                    f.write(f"    {i}. {var:30s} 점수={score:.4f}, lag={lag}분\n")
            else:
                f.write("    없음\n")
            
            f.write("\n")
        
        f.write("="*70 + "\n")
    
    print(f"✓ 요약 리포트 저장: {report_path.name}")
    
    # Excel 요약도 생성
    create_excel_summary(results, output_dir)


def create_excel_summary(results, output_dir):
    """
    Excel 요약 생성
    """
    if not results:
        return
    
    excel_path = output_dir / 'anomaly_groups_summary.xlsx'
    
    # DataFrame 생성
    summary_data = []
    for result in results:
        summary_data.append({
            '그룹': result['group_idx'],
            '시작시간': result['start_time'],
            '종료시간': result['end_time'],
            '지속(분)': result['duration'],
            '타겟변수': result['target_var'],
            'Z-score': round(result['target_z_score'], 2),
            '근본원인1': result['causes'][0][0] if len(result['causes']) > 0 else '',
            'RCA점수1': round(result['causes'][0][1], 2) if len(result['causes']) > 0 else 0,
            'Lag1': result['causes'][0][2] if len(result['causes']) > 0 else 0,
            '근본원인2': result['causes'][1][0] if len(result['causes']) > 1 else '',
            'RCA점수2': round(result['causes'][1][1], 2) if len(result['causes']) > 1 else 0,
            'Lag2': result['causes'][1][2] if len(result['causes']) > 1 else 0,
            '근본원인3': result['causes'][2][0] if len(result['causes']) > 2 else '',
            'RCA점수3': round(result['causes'][2][1], 2) if len(result['causes']) > 2 else 0,
            'Lag3': result['causes'][2][2] if len(result['causes']) > 2 else 0,
            '그래프파일': result['output_file']
        })
    
    df = pd.DataFrame(summary_data)
    
    # Excel로 저장 (필터 포함)
    with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='이상그룹요약', index=False)
        
        worksheet = writer.sheets['이상그룹요약']
        worksheet.auto_filter.ref = worksheet.dimensions
        
        # 열 너비 조정
        for idx, col in enumerate(df.columns, 1):
            max_len = max(
                len(str(col)),
                df[col].astype(str).str.len().max()
            )
            from openpyxl.utils import get_column_letter
            worksheet.column_dimensions[get_column_letter(idx)].width = min(max_len + 2, 50)
    
    print(f"✓ Excel 요약 저장: {excel_path.name}")


# ============================================================
# 메인 함수에 통합
# ============================================================
def main_with_group_analysis():
    """
    기존 analyze_db_server_standalone.py의 main()에 추가할 내용
    """
    # ... (기존 코드)
    
    # 이상 그룹별 상세 분석 추가
    print("\n" + "="*70)
    print("7. 이상 그룹별 상세 분석 (개별 그래프 생성)")
    print("="*70)
    
    results_detailed, groups = analyze_all_anomaly_groups(
        data=selected_data,
        anomaly_indices=anomaly_indices,
        datetime_series=datetime_series,
        grca=grca,
        output_dir=output_dir / 'anomaly_groups',  # 하위 폴더
        max_gap=3,  # 3분 이내 연속 이상은 하나로
        context_window=50  # 전후 50분 표시
    )
    
    print(f"\n✓ {len(results_detailed)}개 이상 그룹 분석 완료")
    print(f"✓ 개별 그래프: {output_dir / 'anomaly_groups'}/")


if __name__ == "__main__":
    # 테스트용
    print("이 파일은 analyze_db_server_standalone.py에 통합해서 사용하세요.")
    print("\n사용법:")
    print("1. 이 파일의 함수들을 analyze_db_server_standalone.py에 추가")
    print("2. main() 함수에서 analyze_all_anomaly_groups() 호출")
