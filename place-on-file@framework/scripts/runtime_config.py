# -*- coding: utf-8 -*-
"""runtime_config.py — 运行时配置读取层（本文件随包发布，无隐私）

所有原本硬编码的个人/环境信息（姓名、公司、网址、路径、账号）都改为从
技能根目录的 profile.json 读取。profile.json 由 init.py 生成，不随包发布。

业务知识类键（suppliers / projects / locations / subjects）初始为空，
由 learn 工具从你自己的真实文件学习生成，无需手填。
"""
import json
import os

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PROFILE = os.path.join(_ROOT, "profile.json")
_cache = None


def _load():
    global _cache
    if _cache is None:
        try:
            with open(_PROFILE, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:
            _cache = {}
    return _cache


def cfg_get(key, default=""):
    """读一个标量配置；未填或占位符（<...>）时返回 default。"""
    v = _load().get(key, default)
    if v is None or (isinstance(v, str) and (not v.strip() or v.strip().startswith("<"))):
        return default
    return v


def cfg_dict(key):
    """读一个字典配置（业务知识，学习生成）；缺失返回空字典。"""
    v = _load().get(key, {})
    return v if isinstance(v, dict) else {}


def profile_path():
    return _PROFILE
