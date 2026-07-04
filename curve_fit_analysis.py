"""
股票数据曲线拟合分析与预测
目标: 600519.SS (贵州茅台)
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from scipy.optimize import curve_fit
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error
import warnings
warnings.filterwarnings('ignore')

plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'SimHei', 'STHeiti']
plt.rcParams['axes.unicode_minus'] = False

# ── 1. 加载与预处理 ──────────────────────────────────────────────
df = pd.read_csv('output/yf_sample/600519.SS.csv', parse_dates=['date'])
df = df.sort_values('date').reset_index(drop=True)

print("=" * 60)
print("数据概览")
print("=" * 60)
print(f"数据范围: {df['date'].iloc[0].strftime('%Y-%m-%d')} ~ {df['date'].iloc[-1].strftime('%Y-%m-%d')}")
print(f"总行数: {len(df)}")
print(f"\n缺失值统计:")
print(df.isnull().sum())
print(f"\n收盘价统计:")
print(df['close'].describe())

# 检测异常值 (IQR方法)
Q1 = df['close'].quantile(0.25)
Q3 = df['close'].quantile(0.75)
IQR = Q3 - Q1
lower_bound = Q1 - 1.5 * IQR
upper_bound = Q3 + 1.5 * IQR
outliers = df[(df['close'] < lower_bound) | (df['close'] > upper_bound)]
print(f"\n异常值检测 (IQR方法): {len(outliers)} 个异常点")
if len(outliers) > 0:
    print(f"  异常值范围: < {lower_bound:.2f} 或 > {upper_bound:.2f}")

# 准备拟合数据: 用交易日序号作为x轴
df['day_num'] = np.arange(len(df))
x = df['day_num'].values.astype(float)
y = df['close'].values

# ── 2. 定义多种拟合模型 ──────────────────────────────────────────

# 多项式拟合 (不同阶数)
def poly_fit(x, degree):
    coeffs = np.polyfit(x, y, degree)
    return np.poly1d(coeffs)

# 指数拟合: y = a * exp(b * x) + c
def exp_func(x, a, b, c):
    return a * np.exp(b * x) + c

# 对数拟合: y = a * ln(x + 1) + b
def log_func(x, a, b):
    return a * np.log(x + 1) + b

# 幂函数拟合: y = a * x^b + c
def power_func(x, a, b, c):
    return a * np.power(np.maximum(x, 1e-10), b) + c

# 逻辑斯蒂拟合: y = L / (1 + exp(-k*(x-x0)))
def logistic_func(x, L, k, x0):
    return L / (1 + np.exp(-k * (x - x0)))

# ── 3. 交叉验证与模型评估 ────────────────────────────────────────

def evaluate_model(model_func, x, y, params=None):
    """评估模型，返回R², RMSE, MAE"""
    if params is not None:
        y_pred = model_func(x, *params)
    else:
        y_pred = model_func(x)
    r2 = r2_score(y, y_pred)
    rmse = np.sqrt(mean_squared_error(y, y_pred))
    mae = mean_absolute_error(y, y_pred)
    return r2, rmse, mae, y_pred

print("\n" + "=" * 60)
print("模型拟合与评估")
print("=" * 60)

results = {}

# 3.1 多项式拟合 (1-5阶)
for degree in range(1, 6):
    coeffs = np.polyfit(x, y, degree)
    poly_func = np.poly1d(coeffs)
    y_pred = poly_func(x)
    r2, rmse, mae, _ = evaluate_model(poly_func, x, y)
    results[f'多项式({degree}阶)'] = {
        'r2': r2, 'rmse': rmse, 'mae': mae,
        'type': 'poly', 'degree': degree, 'coeffs': coeffs,
        'func': poly_func
    }
    print(f"  多项式({degree}阶): R²={r2:.6f}, RMSE={rmse:.2f}, MAE={mae:.2f}")

# 3.2 指数拟合
try:
    popt_exp, _ = curve_fit(exp_func, x, y, maxfev=10000, p0=[1000, -0.005, 1300])
    r2, rmse, mae, _ = evaluate_model(exp_func, x, y, popt_exp)
    results['指数拟合'] = {
        'r2': r2, 'rmse': rmse, 'mae': mae,
        'type': 'exp', 'params': popt_exp
    }
    print(f"  指数拟合:     R²={r2:.6f}, RMSE={rmse:.2f}, MAE={mae:.2f}")
except Exception as e:
    print(f"  指数拟合:     失败 ({e})")

# 3.3 对数拟合
try:
    popt_log, _ = curve_fit(log_func, x, y, maxfev=10000, p0=[-100, 1500])
    r2, rmse, mae, _ = evaluate_model(log_func, x, y, popt_log)
    results['对数拟合'] = {
        'r2': r2, 'rmse': rmse, 'mae': mae,
        'type': 'log', 'params': popt_log
    }
    print(f"  对数拟合:     R²={r2:.6f}, RMSE={rmse:.2f}, MAE={mae:.2f}")
except Exception as e:
    print(f"  对数拟合:     失败 ({e})")

# 3.4 幂函数拟合
try:
    popt_power, _ = curve_fit(power_func, x, y, maxfev=10000, p0=[100, 0.5, 1300])
    r2, rmse, mae, _ = evaluate_model(power_func, x, y, popt_power)
    results['幂函数拟合'] = {
        'r2': r2, 'rmse': rmse, 'mae': mae,
        'type': 'power', 'params': popt_power
    }
    print(f"  幂函数拟合:   R²={r2:.6f}, RMSE={rmse:.2f}, MAE={mae:.2f}")
except Exception as e:
    print(f"  幂函数拟合:   失败 ({e})")

# 3.5 逻辑斯蒂拟合
try:
    popt_logistic, _ = curve_fit(logistic_func, x, y, maxfev=10000, p0=[2000, -0.02, 60])
    r2, rmse, mae, _ = evaluate_model(logistic_func, x, y, popt_logistic)
    results['逻辑斯蒂拟合'] = {
        'r2': r2, 'rmse': rmse, 'mae': mae,
        'type': 'logistic', 'params': popt_logistic
    }
    print(f"  逻辑斯蒂拟合: R²={r2:.6f}, RMSE={rmse:.2f}, MAE={mae:.2f}")
except Exception as e:
    print(f"  逻辑斯蒂拟合: 失败 ({e})")

# ── 4. 选择最优模型 ──────────────────────────────────────────────

best_name = max(results, key=lambda k: results[k]['r2'])
best_model = results[best_name]
print(f"\n{'=' * 60}")
print(f"最优模型: {best_name}")
print(f"  R²  = {best_model['r2']:.6f}")
print(f"  RMSE = {best_model['rmse']:.2f}")
print(f"  MAE  = {best_model['mae']:.2f}")

# ── 5. 时间序列交叉验证 ─────────────────────────────────────────

print(f"\n{'=' * 60}")
print("时间序列交叉验证 (5折)")
print("=" * 60)

tscv = TimeSeriesSplit(n_splits=5)
cv_scores = []

for fold, (train_idx, test_idx) in enumerate(tscv.split(x), 1):
    x_train, x_test = x[train_idx], x[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    # 用最优模型类型在训练集上重新拟合
    if best_model['type'] == 'poly':
        degree = best_model['degree']
        coeffs_cv = np.polyfit(x_train, y_train, degree)
        func_cv = np.poly1d(coeffs_cv)
        y_pred_cv = func_cv(x_test)
    elif best_model['type'] == 'exp':
        popt_cv, _ = curve_fit(exp_func, x_train, y_train, maxfev=10000, p0=[1000, -0.005, 1300])
        y_pred_cv = exp_func(x_test, *popt_cv)
    elif best_model['type'] == 'log':
        popt_cv, _ = curve_fit(log_func, x_train, y_train, maxfev=10000, p0=[-100, 1500])
        y_pred_cv = log_func(x_test, *popt_cv)
    elif best_model['type'] == 'power':
        popt_cv, _ = curve_fit(power_func, x_train, y_train, maxfev=10000, p0=[100, 0.5, 1300])
        y_pred_cv = power_func(x_test, *popt_cv)
    elif best_model['type'] == 'logistic':
        popt_cv, _ = curve_fit(logistic_func, x_train, y_train, maxfev=10000, p0=[2000, -0.02, 60])
        y_pred_cv = logistic_func(x_test, *popt_cv)

    r2_cv = r2_score(y_test, y_pred_cv)
    rmse_cv = np.sqrt(mean_squared_error(y_test, y_pred_cv))
    cv_scores.append({'fold': fold, 'r2': r2_cv, 'rmse': rmse_cv})
    print(f"  Fold {fold}: R²={r2_cv:.6f}, RMSE={rmse_cv:.2f}")

cv_r2_mean = np.mean([s['r2'] for s in cv_scores])
cv_rmse_mean = np.mean([s['rmse'] for s in cv_scores])
print(f"\n  交叉验证平均: R²={cv_r2_mean:.6f}, RMSE={cv_rmse_mean:.2f}")

# ── 6. 预测未来数据 ──────────────────────────────────────────────

future_days = 30  # 预测未来30个交易日
x_future = np.arange(len(x), len(x) + future_days)
dates_future = pd.bdate_range(start=df['date'].iloc[-1] + pd.Timedelta(days=1), periods=future_days)

# 生成预测值
if best_model['type'] == 'poly':
    y_future = best_model['func'](x_future)
elif best_model['type'] == 'exp':
    y_future = exp_func(x_future, *best_model['params'])
elif best_model['type'] == 'log':
    y_future = log_func(x_future, *best_model['params'])
elif best_model['type'] == 'power':
    y_future = power_func(x_future, *best_model['params'])
elif best_model['type'] == 'logistic':
    y_future = logistic_func(x_future, *best_model['params'])

# 计算置信区间 (基于残差标准差)
y_fit = None
if best_model['type'] == 'poly':
    y_fit = best_model['func'](x)
elif best_model['type'] == 'exp':
    y_fit = exp_func(x, *best_model['params'])
elif best_model['type'] == 'log':
    y_fit = log_func(x, *best_model['params'])
elif best_model['type'] == 'power':
    y_fit = power_func(x, *best_model['params'])
elif best_model['type'] == 'logistic':
    y_fit = logistic_func(x, *best_model['params'])

residuals = y - y_fit
residual_std = np.std(residuals)

# 预测区间随时间扩大
t_factor = np.sqrt(1 + np.arange(1, future_days + 1) / len(x))
upper_95 = y_future + 1.96 * residual_std * t_factor
lower_95 = y_future - 1.96 * residual_std * t_factor
upper_68 = y_future + 1.0 * residual_std * t_factor
lower_68 = y_future - 1.0 * residual_std * t_factor

print(f"\n{'=' * 60}")
print(f"未来{future_days}个交易日预测 (基于 {best_name})")
print("=" * 60)
print(f"{'日期':<14}{'预测收盘价':>12}{'95%置信区间':>28}")
print("-" * 56)
for i in range(future_days):
    date_str = dates_future[i].strftime('%Y-%m-%d')
    print(f"{date_str:<14}{y_future[i]:>12.2f}  [{lower_95[i]:>10.2f}, {upper_95[i]:>10.2f}]")

# ── 7. 可视化 ────────────────────────────────────────────────────

fig, axes = plt.subplots(2, 2, figsize=(18, 12))
fig.suptitle('600519.SS 曲线拟合分析与预测', fontsize=16, fontweight='bold')

# 7.1 原始数据 + 拟合曲线 + 预测
ax1 = axes[0, 0]
ax1.plot(df['date'], y, 'b-', linewidth=1.5, label='实际收盘价', alpha=0.8)
ax1.plot(df['date'], y_fit, 'r--', linewidth=2, label=f'拟合曲线 ({best_name})', alpha=0.8)
ax1.plot(dates_future, y_future, 'g-', linewidth=2, label='预测', alpha=0.8)
ax1.fill_between(dates_future, lower_95, upper_95, alpha=0.15, color='green', label='95% 置信区间')
ax1.fill_between(dates_future, lower_68, upper_68, alpha=0.2, color='green', label='68% 置信区间')
ax1.set_title('价格趋势与预测')
ax1.set_xlabel('日期')
ax1.set_ylabel('收盘价')
ax1.legend(loc='best', fontsize=8)
ax1.grid(True, alpha=0.3)
ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
ax1.tick_params(axis='x', rotation=45)

# 7.2 残差分析
ax2 = axes[0, 1]
ax2.plot(df['date'], residuals, 'b-', alpha=0.6, linewidth=1)
ax2.axhline(y=0, color='r', linestyle='--', linewidth=1.5)
ax2.fill_between(df['date'], residuals, 0, where=residuals > 0, alpha=0.3, color='red')
ax2.fill_between(df['date'], residuals, 0, where=residuals < 0, alpha=0.3, color='blue')
ax2.set_title(f'残差分析 (标准差={residual_std:.2f})')
ax2.set_xlabel('日期')
ax2.set_ylabel('残差')
ax2.grid(True, alpha=0.3)
ax2.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
ax2.tick_params(axis='x', rotation=45)

# 7.3 模型对比 (R²柱状图)
ax3 = axes[1, 0]
model_names = list(results.keys())
r2_values = [results[k]['r2'] for k in model_names]
colors = ['#2ecc71' if name == best_name else '#3498db' for name in model_names]
bars = ax3.barh(model_names, r2_values, color=colors, alpha=0.8)
ax3.set_title('模型对比 (R²)')
ax3.set_xlabel('R² 值')
ax3.set_xlim(min(0, min(r2_values) - 0.1), 1.05)
for bar, val in zip(bars, r2_values):
    ax3.text(bar.get_width() + 0.01, bar.get_y() + bar.get_height()/2,
             f'{val:.4f}', va='center', fontsize=9)
ax3.grid(True, alpha=0.3, axis='x')

# 7.4 Q-Q图 (残差正态性检验)
ax4 = axes[1, 1]
from scipy import stats
sorted_residuals = np.sort(residuals)
theoretical_quantiles = stats.norm.ppf(np.linspace(0.01, 0.99, len(sorted_residuals)))
ax4.scatter(theoretical_quantiles, sorted_residuals, alpha=0.5, s=15, color='steelblue')
# 参考线
min_val = min(theoretical_quantiles.min(), sorted_residuals.min())
max_val = max(theoretical_quantiles.max(), sorted_residuals.max())
ax4.plot([min_val, max_val], [min_val * residual_std, max_val * residual_std],
         'r--', linewidth=1.5, label='正态参考线')
ax4.set_title('Q-Q 图 (残差正态性检验)')
ax4.set_xlabel('理论分位数')
ax4.set_ylabel('样本分位数')
ax4.legend()
ax4.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('output/yf_sample/curve_fit_result.png', dpi=150, bbox_inches='tight')
print(f"\n可视化图表已保存至: output/yf_sample/curve_fit_result.png")
plt.close()

# ── 8. 保存预测结果 ──────────────────────────────────────────────
forecast_df = pd.DataFrame({
    'date': dates_future,
    'predicted_close': np.round(y_future, 2),
    'upper_95': np.round(upper_95, 2),
    'lower_95': np.round(lower_95, 2),
    'upper_68': np.round(upper_68, 2),
    'lower_68': np.round(lower_68, 2)
})
forecast_df.to_csv('output/yf_sample/forecast_result.csv', index=False)
print(f"预测结果已保存至: output/yf_sample/forecast_result.csv")

# ── 9. 总结 ──────────────────────────────────────────────────────
print(f"\n{'=' * 60}")
print("分析总结")
print("=" * 60)
print(f"  最优模型: {best_name}")
print(f"  拟合 R²: {best_model['r2']:.6f}")
print(f"  交叉验证 R²: {cv_r2_mean:.6f} (±{np.std([s['r2'] for s in cv_scores]):.6f})")
print(f"  残差标准差: {residual_std:.2f}")
print(f"  预测期数: {future_days} 个交易日")
print(f"  最终预测价格: {y_future[-1]:.2f}")
print(f"  95%置信区间: [{lower_95[-1]:.2f}, {upper_95[-1]:.2f}]")
