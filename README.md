<div align="center">

![:name](https://count.getloli.com/@astrbot_plugins_prompt?name=astrbot_plugins_prompt&theme=minecraft&padding=6&offset=0&align=top&scale=1&pixelated=1&darkmode=auto)

# astrbot_plugin_prompt

![Python Versions](https://img.shields.io/badge/python-3.8%20%7C%203.9%20%7C%203.10-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Version](https://img.shields.io/badge/version-1.0.0-green)

</div>

## 功能简介

基于官方 persona 功能的扩展插件，支持通过命令行添加和切换人格（提示词）。

## 使用方法

### 基础命令

- `/prompt` 或 `/prompt help` 或 `/prompt -h` - 显示插件帮助
- `/prompt list` - 列出所有人格

### 管理员命令

- `/prompt switch <人设名称>` - 切换到指定人格
- `/prompt add <人设名称>` - 添加新人格
  - 执行后会提示发送 `.md` 格式文档
  - 自动解析 markdown 内容并创建人格
  - 可选择立即切换至新人格（60秒内确认）

## 许可证

本项目使用 [MIT 许可证](./LICENSE)。
