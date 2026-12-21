import { call } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, useState } from "react";
import { SteamUtils } from "../backend";

const models = [
  { data: "auto", label: "自动选择" },
  { data: "int8_lite", label: "INT8 Lite（掌机）" },
  { data: "int8", label: "INT8" },
  { data: "int8_rdna2", label: "INT8 RDNA 2" },
  { data: "fp8", label: "FP8（建议 RDNA 4）" },
];

interface Build {
  id: string;
  version: string;
  signed: string;
  experimental: boolean;
}

const describe = (item: Build) =>
  `${item.version} · ${item.signed.slice(0, 10)} · ${item.id.slice(0, 8)}${item.experimental ? "（实验性）" : ""}`;

interface FsrState {
  proton: { name: string; version: string; status: string; supported: boolean }[];
  ready: boolean;
  active: Build | null;
  previous: Build | null;
  imported: Build | null;
  versions: Build[];
  source: string | null;
  model: string;
  indicator: boolean;
  changed: boolean;
}

export const FsrComponent: FC = () => {
  const [state, setState] = useState<FsrState>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const enabled = state && state.model !== "off";

  const request = async (action: "status" | "install" | "apply" | "select" | "rollback", model = "off", indicator = false) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await call("fsr_settings", action, model, indicator) as FsrState | { error: string };
      if ("error" in result) {
        setError(result.error);
        return;
      }
      setState(result);
      if (result.changed) SteamUtils.simpleToast("FSR 设置已保存，重新登录后生效");
      if (action === "install" && result.imported) {
        SteamUtils.simpleToast(result.imported.id === result.active?.id
          ? "组件已校验，当前版本已就绪" : "已加入版本列表，当前选择未变");
      }
      if (action === "select" || action === "rollback") {
        SteamUtils.simpleToast(action === "rollback" ? "已回退，请重启游戏" : "已切换组件，请重启游戏");
      }
    } catch (err) {
      setError("读取或保存失败，请重试并检查 SK Box 日志");
      console.error("FSR settings", err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <PanelSection title="FSR 超分辨率">
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          disabled={busy}
          description={error || (state && "最低要求：GE-Proton 11-16 或 Proton-CachyOS 11.0-20261203。")}
          onClick={() => state ? setState(undefined) : request("status")}
        >
          {busy ? "处理中…" : state ? "收起 FSR 设置" : "管理 FSR 4"}
        </ButtonItem>
      </PanelSectionRow>
      {state && <>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy}
            onClick={() => request("status")}
            description={<div style={{ display: "grid", gap: 4 }}>
              {state.proton.map((tool, i) => (
                <div key={i} style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                  <span>{tool.name} {tool.version}</span>
                  <span style={{ flexShrink: 0 }}>{tool.status}</span>
                </div>
              ))}
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>FSR 组件 {state.active?.version}</span>
                <span>{state.active ? (state.active.experimental ? "实验性" : "已校验") : "未就绪"}</span>
              </div>
            </div>}
          >
            重新检测运行环境
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy}
            description={`将 AMD Adrenalin 显卡驱动包（.exe）或 amdxcffx64.dll 放入 ~/Downloads。${state.source ? ` 本次导入 ${state.imported?.version} · ${state.source}` : ""}`}
            onClick={() => request("install")}
          >
            {state.ready ? `FSR ${state.active?.version} 已校验 · 导入或更新` : "导入 FSR 4 组件"}
          </ButtonItem>
        </PanelSectionRow>
        {state.versions.length > 0 && <PanelSectionRow>
          <DropdownItem
            label="组件版本"
            description="版本 · 签名日期 · 文件指纹。实验性构建尚未验证游戏兼容性，切换后请重启游戏。"
            disabled={busy}
            rgOptions={[
              ...(!state.active ? [{ data: "", label: "请选择组件" }] : []),
              ...state.versions.map(item => ({ data: item.id, label: describe(item) })),
            ]}
            selectedOption={state.active?.id ?? ""}
            onChange={(option) => {
              if (option.data && option.data !== state.active?.id) request("select", option.data);
            }}
          />
        </PanelSectionRow>}
        {state.previous && <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy}
            description={`恢复到 ${describe(state.previous)}，保留模型和水印设置。`}
            onClick={() => request("rollback")}
          >
            一键回退
          </ButtonItem>
        </PanelSectionRow>}
        <PanelSectionRow>
          <ToggleField
            label="全局 FSR 4"
            description="游戏参数 PROTON_FSR4_UPGRADE=1 会覆盖组件路径。请用水印确认实际模型。"
            disabled={busy || (!state.ready && !enabled)}
            checked={state.model !== "off"}
            onChange={(checked) => request("apply", checked ? "auto" : "off")}
          />
        </PanelSectionRow>
        {enabled && state.ready && <>
          <PanelSectionRow>
            <DropdownItem
              label="超分辨率模型"
              description={state.model === "fp8" ? "不支持 FP8 的设备可能回退到 FSR 3。780M 建议选 INT8 Lite。" : undefined}
              disabled={busy}
              rgOptions={models}
              selectedOption={state.model}
              onChange={(option) => request("apply", option.data, state.indicator)}
            />
          </PanelSectionRow>
          <PanelSectionRow>
            <ToggleField
              label="验证水印"
              disabled={busy}
              checked={state.indicator}
              onChange={(checked) => request("apply", state.model, checked)}
            />
          </PanelSectionRow>
        </>}
      </>}
    </PanelSection>
  );
};
