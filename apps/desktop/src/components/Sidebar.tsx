"use no memo";
import { AppShellSection, Stack, Tooltip } from "@mantine/core";
import {
  type Icon,
  IconBinaryTree,
  IconBooks,
  IconBrain,
  IconChess,
  IconCloudDownload,
  IconCpu,
  IconDatabase,
  IconFiles,
  IconList,
  IconSettings,
  IconTarget,
  IconUser,
} from "@tabler/icons-react";
import { Link, useMatchRoute } from "@tanstack/react-router";
import cx from "clsx";
import { useAtomValue } from "jotai";
import { useTranslation } from "react-i18next";
import { showExperimentalFeaturesAtom } from "@/state/atoms";
import classes from "./Sidebar.module.css";

interface NavbarLinkProps {
  icon: Icon;
  label: string;
  url: string;
  active?: boolean;
}

function NavbarLink({ url, icon: Icon, label }: NavbarLinkProps) {
  const match = useMatchRoute();
  return (
    <Tooltip label={label} position="right">
      <Link
        to={url}
        className={cx(classes.link, {
          [classes.active]: match({ to: url, fuzzy: true }) !== false,
        })}
      >
        <Icon size="1.5rem" stroke={1.5} />
      </Link>
    </Tooltip>
  );
}

export interface NavLink {
  icon: Icon;
  label: string;
  url: string;
}

// The Beta-1 core loop: Board · Games · Coach · Practice (Settings is pinned).
export const CORE_LINKS: NavLink[] = [
  { icon: IconChess, label: "Board", url: "/" },
  { icon: IconList, label: "Games", url: "/games" },
  { icon: IconBrain, label: "Coach", url: "/coach" },
  { icon: IconTarget, label: "Practice", url: "/practice" },
];

// Hidden behind Settings → Beta → "Show experimental features" (default off).
export const EXPERIMENTAL_LINKS: NavLink[] = [
  { icon: IconUser, label: "Profile", url: "/profile" },
  { icon: IconBinaryTree, label: "Repertoire", url: "/repertoire" },
  { icon: IconBooks, label: "Training", url: "/training" },
  { icon: IconFiles, label: "PDF", url: "/pdf" },
  { icon: IconCloudDownload, label: "Lichess", url: "/lichess" },
  { icon: IconFiles, label: "Files", url: "/files" },
  { icon: IconDatabase, label: "Databases", url: "/databases" },
  { icon: IconCpu, label: "Engines", url: "/engines" },
];

export function SideBar() {
  const { t } = useTranslation();
  const showExperimental = useAtomValue(showExperimentalFeaturesAtom);

  const renderLinks = (links: NavLink[]) =>
    links.map((link) => (
      <NavbarLink
        {...link}
        label={link.label === "Coach" ? "Coach" : t(`SideBar.${link.label}`)}
        key={link.label}
      />
    ));

  return (
    <>
      <AppShellSection grow>
        <Stack justify="center" gap={0}>
          {renderLinks(CORE_LINKS)}
          {showExperimental && renderLinks(EXPERIMENTAL_LINKS)}
        </Stack>
      </AppShellSection>
      <AppShellSection>
        <Stack justify="center" gap={0}>
          <NavbarLink icon={IconSettings} label={t("SideBar.Settings")} url="/settings" />
        </Stack>
      </AppShellSection>
    </>
  );
}
