import { zhCommon } from './common';
import { zhChart } from './chart';
import { zhNav } from './nav';
import { zhDash } from './dash';
import { zhAdmin } from './admin';
import { zhDocs } from './docs';
import { zhUser } from './user';
import { zhCockpit } from './cockpit';

export const zhCN = {
  ...zhCommon,
  chart: zhChart,
  nav: zhNav,
  dash: zhDash,
  admin: zhAdmin,
  docs: zhDocs,
  user: zhUser,
  cockpit: zhCockpit,
};
