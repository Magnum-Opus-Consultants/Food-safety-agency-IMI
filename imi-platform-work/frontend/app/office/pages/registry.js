// Every tab of the office website, by the id of Louis's design (../views.js PAGES). The frame (../page.js) shows PAGE_COMPONENTS[id]
// and asks PAGE_COUNTS[id] for the small number on the tab. A tab's builder only edits its own file; this list stays as it is.
import MorningPage, * as morningMod from './morning';
import AbattoirsPage, * as abattoirsMod from './abattoirs';
import DailyPage, * as dailyMod from './daily';
import VisitsPage, * as visitsMod from './visits';
import SchedPage, * as schedMod from './sched';
import NcPage, * as ncMod from './nc';
import EvalsPage, * as evalsMod from './evals';
import PeoplePage, * as peopleMod from './people';
import ReportsPage, * as reportsMod from './reports';
import InputPage, * as inputMod from './input';
import CompliancePage, * as complianceMod from './compliance';
import HasPage, * as hasMod from './has';
import ClassifyPage, * as classifyMod from './classify';
import LayoutsPage, * as layoutsMod from './layouts';
import AccessPage, * as accessMod from './access';
import QuestionsPage, * as questionsMod from './questions';

export const PAGE_COMPONENTS = {
  morning: MorningPage,
  abattoirs: AbattoirsPage,
  daily: DailyPage,
  visits: VisitsPage,
  sched: SchedPage,
  nc: NcPage,
  evals: EvalsPage,
  people: PeoplePage,
  reports: ReportsPage,
  input: InputPage,
  compliance: CompliancePage,
  has: HasPage,
  classify: ClassifyPage,
  layouts: LayoutsPage,
  access: AccessPage,
  questions: QuestionsPage,
};

const MODS = { morning: morningMod, abattoirs: abattoirsMod, daily: dailyMod, visits: visitsMod, sched: schedMod, nc: ncMod, evals: evalsMod, people: peopleMod, reports: reportsMod, input: inputMod, compliance: complianceMod, has: hasMod, classify: classifyMod, layouts: layoutsMod, access: accessMod, questions: questionsMod };
export const PAGE_COUNTS = Object.fromEntries(Object.entries(MODS).filter(([, m]) => typeof m.count === 'function').map(([k, m]) => [k, m.count]));
