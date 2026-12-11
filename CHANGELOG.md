# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-11

### Added

- 从实战 skill `bbdc-emu-control` 整理开源的首个正式版本
- 5 个核心脚本：`bbdc_v3`（完整学习器）、`bbdc_v3_unknown`（对照实验）、`review_explore`（复习探索器）、`review_interval`（间隔实验）、`analyze_flow`（日志分析）
- 环境变量配置支持：`MUMU_ADB_ADDR` / `BBDC_PKG` / `MUMU_ADB_OUT_DIR`
- 纯逻辑单元测试（不依赖模拟器即可运行）
- WorkBuddy Skill 入口 `SKILL.md`
- MIT 开源许可

### Changed

- `review_explore.py` / `review_interval.py`：移除硬编码的本机绝对路径，输出目录改为可配置
- `review_explore.py` / `review_interval.py`：ADB 连接改为惰性连接，import 模块不再要求模拟器在线

### Notes

- 核心算法（颜色反推判据、界面分类、坐标点击策略）保持不变，延续实战验证过的行为
