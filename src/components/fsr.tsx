import { call } from "@decky/api";
import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { FC, useState } from "react";
import { SteamUtils } from "../backend";

const models = [
  { data: "auto", label: "自动选择" },
  { data: "int8_lite", label: "INT8 Lite（掌机）" },
  { data: "int8", label: "INT8" },
  { data: "int8_rdna2", label: "INT8 RDNA 2" },
  { data: "fp8", label: "FP8" },
];

interface FsrState {
  ready: boolean;
  model: string;
  indicator: boolean;
  changed: boolean;
}

export const FsrComponent: FC = () => {
  const [state, setState] = useState<FsrState>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const enabled = state && state.model !== "off";

  const request = async (action: "status" | "install" | "apply", model = "off", indicator = false) => {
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
      if (action === "install") SteamUtils.simpleToast("FSR 4.1.2 组件校验通过");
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
          description={error || (state && "适用于支持模型选择的 GE-Proton 和 Proton-CachyOS。重新登录后生效，单游戏参数优先。")}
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
            description="将 AMD 26.11.1 的 RDNA Windows 驱动包或从中提取的 amdxcffx64.dll 放入 ~/Downloads。"
            onClick={() => request("install")}
          >
            {state.ready ? "4.1.2 已校验 · 重新导入" : "导入 FSR 4.1.2"}
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="全局 FSR 4"
            disabled={busy || (!state.ready && !enabled)}
            checked={state.model !== "off"}
            onChange={(checked) => request("apply", checked ? "auto" : "off")}
          />
        </PanelSectionRow>
        {enabled && state.ready && <>
          <PanelSectionRow>
            <DropdownItem
              label="超分辨率模型"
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
