// Headless checks for the staffing ceiling, the validation and the evaluation.
// Run: npm test   (or npx tsx scripts/test-optimizer.mts)
import { readFileSync } from 'node:fs';
import Papa from 'papaparse';
import type { Employee, MatchScore, Project, TeamAssignment } from '../src/lib/types';
import { optimizeAssignments, validateAssignments } from '../src/lib/optimizer';
import { evaluateModel, pairKey } from '../src/lib/evaluation';

// A small random generator with a fixed seed, so every run checks the same cases.
let state = 7;
const random = () => { state = (state * 1664525 + 1013904223) % 4294967296; return state / 4294967296; };
const pick = <T,>(list: T[]): T => list[Math.floor(random() * list.length)];
const between = (a: number, b: number) => a + Math.floor(random() * (b - a + 1));

const person = (id: string, role_category: string, level: string): Employee => ({
  employee_id: id, name: id, level, role_category, years_experience: 3, primary_domain: 'Cloud', skills: [], tech_tags: [],
  personality_openness: between(1, 5), personality_conscientiousness: between(1, 5), personality_extraversion: between(1, 5),
  personality_agreeableness: between(1, 5), personality_neuroticism: between(1, 5),
  education: { degree: '', field: '', university: '' }, previous_companies: [], past_projects_count: 1, avg_past_performance: 3.5,
  primary_location: '', timezone_offset: 0, can_work_across_timezones: true, current_staffed: false, available_from: '2020-01-01', diversity_group: '',
});
const project = (id: string, required_roles: Project['required_roles'], min: number, target: number, max: number): Project => ({
  project_id: id, title: id, description: '', domain: 'Cloud', priority: between(1, 5), required_team_size_min: min,
  required_team_size_target: target, required_team_size_max: max, required_roles, required_skills: [], tech_requirements: [],
  duration_weeks: 10, target_start_date: '2026-01-01', status: 'pipeline',
});

const checks: Array<[string, boolean, string]> = [];

// 1. No plan may beat the ceiling, and the validator agrees with the plan.
const CATEGORIES: Array<[string, string]> = [['Junior', 'L3'], ['Mid', 'L4'], ['Senior', 'L5'], ['Staff', 'L6'], ['Project Manager', 'L5']];
let beaten = 0, doubled = 0, assigned = 0;
for (let round = 0; round < 2000; round++) {
  const people = Array.from({ length: between(4, 14) }, (_, i) => person(`E${i}`, ...pick(CATEGORIES)));
  const projects = Array.from({ length: between(1, 3) }, (_, i) => {
    const roles = [
      { role: 'Software Engineer', min_level: pick(['L3', 'L4']), count: between(1, 3) },
      { role: 'Tech Lead', min_level: 'L5', count: between(0, 2) },
      { role: 'Project Manager', min_level: 'L4', count: between(0, 1) },
    ].filter(r => r.count);
    const target = between(2, 5);
    return project(`P${i}`, roles, 2, target, target + between(0, 2));
  });
  const scores = projects.flatMap(p => people.map(e => (
    { employee_id: e.employee_id, project_id: p.project_id, score: between(10, 100) / 10 } as MatchScore)));
  const plan = optimizeAssignments(projects, people, scores);
  if (plan.totalScore > plan.upperBound + 0.051) beaten++;      // both are rounded to 0.1
  const everybody = plan.assignments.flatMap(a => a.employees);
  if (new Set(everybody).size !== everybody.length) doubled++;
  assigned += everybody.length;
}
checks.push(['no plan beats the ceiling', beaten === 0, `${beaten} of 2000 random cases`]);
checks.push(['nobody is staffed twice', doubled === 0 && assigned > 0, `${assigned} people assigned`]);

// 2. One person fills one role.
const team = (...employees: string[]): TeamAssignment[] => [{ project_id: 'P', employees, teamScore: 0, cohesion: 0, individualScores: {} }];
const lead = person('LEAD', 'Senior', 'L5'), mid = person('MID', 'Mid', 'L4');
const two = project('P', [{ role: 'Software Engineer', min_level: 'L3', count: 1 }, { role: 'Tech Lead', min_level: 'L5', count: 1 }], 1, 2, 2);
const alone = validateAssignments(team('LEAD'), [lead, mid], [two]);
checks.push(['a senior alone does not fill two roles', alone.length === 1, alone.join('; ')]);
for (const order of [['LEAD', 'MID'], ['MID', 'LEAD']]) {
  const notes = validateAssignments(team(...order), [lead, mid], [two]);
  checks.push([`both roles count as filled (${order.join(', ')})`, notes.length === 0, notes.join('; ') || 'no notes']);
}

// 3. The evaluation uses only predictions for unseen assignments, and the learned signal helps.
const read = (file: string) => Papa.parse<Record<string, string>>(
  readFileSync(new URL(`../public/data/${file}`, import.meta.url), 'utf8'), { header: true, skipEmptyLines: true }).data;
const typed = (row: Record<string, string>) => Object.fromEntries(Object.entries(row).map(([k, v]) => {
  if (/^[[{]/.test(v)) return [k, JSON.parse(v)];
  return [k, v !== '' && !Number.isNaN(Number(v)) ? Number(v) : v];
}));
const employees = read('employees.csv').map(typed) as unknown as Employee[];
const projects = read('projects.csv').map(typed) as unknown as Project[];
const history = read('historical_assignments.csv').map(typed) as never;
const rows = read('mf_heldout.csv');
const heldOut = Object.fromEntries(rows.map(r => [pairKey(r.employee_id, r.project_id), Number(r.mf_prediction)]));
const learned = evaluateModel(employees, projects, history, heldOut);
const neutral = evaluateModel(employees, projects, history, Object.fromEntries(Object.keys(heldOut).map(k => [k, 3])));
checks.push(['every past assignment is evaluated', learned.n === rows.length && learned.n > 0, `${learned.n}`]);
checks.push(['the learned signal improves the score', learned.correlation > neutral.correlation + 0.02
  && learned.topDecilePrecision > neutral.topDecilePrecision, `r ${neutral.correlation} → ${learned.correlation}, top 10% ${neutral.topDecilePrecision} → ${learned.topDecilePrecision}`]);

for (const [name, pass, detail] of checks) console.log(`  ${pass ? 'PASS' : 'FAIL'} — ${name}  (${detail})`);
const passed = checks.filter(c => c[1]).length;
console.log(`\n${passed} of ${checks.length} checks passed`);
process.exit(passed === checks.length ? 0 : 1);
