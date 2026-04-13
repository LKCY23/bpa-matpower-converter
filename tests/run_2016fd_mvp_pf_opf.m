function run_2016fd_mvp_pf_opf(case_path)
% Run the 2016FD MATPOWER MVP case through PF first, then OPF fallback.

root_dir = 'G:/Large-scale Grid Power Flow Calculation Example Project';
if nargin == 0
    case_path = fullfile(root_dir, 'output', 'case2016fd_matpower_mvp.m');
end

[case_dir, case_name, ~] = fileparts(case_path);
report_file = fullfile(case_dir, [case_name '_pf_opf_report.txt']);
pf_save = fullfile(case_dir, [case_name '_pf_solved.m']);
opf_save = fullfile(case_dir, [case_name '_opf_solved.m']);

fid = fopen(report_file, 'w', 'n', 'UTF-8');
if fid == -1
    error('Cannot open report file: %s', report_file);
end
cleanupObj = onCleanup(@() fclose(fid)); %#ok<NASGU>

fprintf(fid, '2016FD MATPOWER MVP PF/OPF runner\n');
fprintf(fid, '================================\n\n');

matpower_candidates = {
    'C:/Users/admin/Downloads/matpower8.1/matpower8.1'
    'C:/Users/admin/Downloads/matpower8.1'
};

mp_root = '';
for k = 1:numel(matpower_candidates)
    if exist(matpower_candidates{k}, 'dir')
        mp_root = matpower_candidates{k};
        break;
    end
end

if isempty(mp_root)
    fprintf(fid, 'MATPOWER root not found.\n');
    error('MATPOWER root not found in known candidate paths.');
end

addpath(genpath(mp_root));
fprintf(fid, 'case_path: %s\n', case_path);
fprintf(fid, 'matpower_root: %s\n', mp_root);

mpc = loadcase(case_path);
if isfield(mpc, 'dcline') && ~isempty(mpc.dcline)
    if exist('toggle_dcline', 'file')
        mpc = toggle_dcline(mpc, 'on');
        fprintf(fid, 'toggle_dcline: enabled\n');
    else
        fprintf(fid, 'toggle_dcline: missing\n');
    end
else
    fprintf(fid, 'toggle_dcline: no dcline field\n');
end

pfopt = mpoption('verbose', 0, 'out.all', 0, 'pf.enforce_q_lims', 1);
pf_results = runpf(mpc, pfopt);
fprintf(fid, 'runpf_success: %d\n', pf_results.success);
if isfield(pf_results, 'iterations')
    fprintf(fid, 'runpf_iterations: %d\n', pf_results.iterations);
end
fprintf(fid, 'runpf_vm_min: %.6f\n', min(pf_results.bus(:, 8)));
fprintf(fid, 'runpf_vm_max: %.6f\n', max(pf_results.bus(:, 8)));

if pf_results.success
    savecase(pf_save, pf_results);
    fprintf(fid, 'saved_pf_case: %s\n', pf_save);
    fprintf(fid, 'done\n');
    fprintf('Wrote %s\n', report_file);
    return;
end

opfopt = mpoption('verbose', 0, 'out.all', 0, 'opf.ac.solver', 'MIPS');
opf_results = runopf(mpc, opfopt);
fprintf(fid, 'runopf_success: %d\n', opf_results.success);
if isfield(opf_results, 'iterations')
    fprintf(fid, 'runopf_iterations: %d\n', opf_results.iterations);
end
if opf_results.success
    savecase(opf_save, opf_results);
    fprintf(fid, 'saved_opf_case: %s\n', opf_save);
    fprintf(fid, 'opf_vm_min: %.6f\n', min(opf_results.bus(:, 8)));
    fprintf(fid, 'opf_vm_max: %.6f\n', max(opf_results.bus(:, 8)));
    fprintf(fid, 'opf_total_gen_mw: %.6f\n', sum(opf_results.gen(:, 2)));
end

fprintf(fid, 'done\n');
fprintf('Wrote %s\n', report_file);
end
