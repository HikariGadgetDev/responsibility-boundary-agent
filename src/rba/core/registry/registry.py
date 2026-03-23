# ResponsibilityBoundaryAgent/src/rba/core/registry/registry.py
"""
Probe / Check プラグインレジストリ。

移植元: MCP download_engine_plugins.py
変更点: Downloader → Probe/Check に読み替え。語彙を完全に監査寄せ。
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Mapping, Protocol, Sequence, Type, runtime_checkable


@runtime_checkable
class Probe(Protocol):
    """
    監査実行の最小インターフェース。

    1 つの Probe は「1 種類の観測」を行い、結果を返す。
    """
    name: str

    def run(
        self,
        context: Mapping[str, Any],
    ) -> Sequence[str]:
        """観測を実行し、生成したファイルパスのリストを返す。"""
        ...


# name -> factory(context) -> Probe
ProbeFactory = Callable[[Mapping[str, Any]], Probe]

_PROBE_REGISTRY: Dict[str, ProbeFactory] = {}


def register_probe(
    name: str | None = None,
) -> Callable[[Type[Any]], Type[Any]]:
    """
    Probe クラスをレジストリへ登録するデコレータ。

    @register_probe()         → クラスの name 属性を使う
    @register_probe("http")   → 指定した名前で登録する
    """

    def decorator(cls: Type[Any]) -> Type[Any]:
        key = name or getattr(cls, "name", None)
        if not key or not isinstance(key, str):
            raise ValueError(
                "Probe class must define a string 'name' "
                "or pass name=... to register_probe"
            )

        def factory(context: Mapping[str, Any]) -> Probe:
            return cls()  # type: ignore[return-value]

        _PROBE_REGISTRY[key] = factory
        return cls

    return decorator


def build_default_probes(
    context: Mapping[str, Any] | None = None,
) -> Dict[str, Probe]:
    """レジストリに登録されている全 Probe をインスタンス化して返す。"""
    ctx = context or {}
    return {
        name: factory(ctx)
        for name, factory in _PROBE_REGISTRY.items()
    }


def list_registered() -> list[str]:
    """登録済み Probe 名の一覧。"""
    return list(_PROBE_REGISTRY.keys())
