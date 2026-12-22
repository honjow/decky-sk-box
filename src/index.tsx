import {
  ButtonItem,
  definePlugin,
  PanelSection,
  PanelSectionRow,
  staticClasses,
} from "@decky/ui";
import { FC, useState } from "react";
import { FaDemocrat } from "react-icons/fa";
import {
  AdvanceComponent,
  FsrComponent,
  AutoUpdateComponent,
  FrzrCtlComponent,
  MoreComponent,
  GeneralComponent,
  ToolComponent,
} from "./components";
import { PluginManager } from "./backend";

// Decky unmounts the panel when the quick access menu closes.
let fsrOpen = false;

const Content: FC<{}> = () => {
  const [showFsr, setShowFsr] = useState(fsrOpen);
  const navigate = (open: boolean) => {
    fsrOpen = open;
    setShowFsr(open);
  };
  if (showFsr) return <FsrComponent onBack={() => navigate(false)} />;

  return (
    <>
      <ToolComponent />
      <GeneralComponent />
      <AdvanceComponent />
      <PanelSection title="FSR 超分辨率">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => navigate(true)}>管理 FSR 4</ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      <FrzrCtlComponent />
      <AutoUpdateComponent />
      <MoreComponent />
    </>
  );
};

export default definePlugin(() => {
  PluginManager.register();

  return {
    title: <div className={staticClasses.Title}>SK Box</div>,
    content: <Content />,
    icon: <FaDemocrat />,
    onDismount() {
      PluginManager.unregister();
    },
  };
});
