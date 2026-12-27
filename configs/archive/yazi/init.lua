local ok_fb, full_border = pcall(require, "full-border")
if ok_fb then full_border:setup() end
local ok_git, git = pcall(require, "git")
if ok_git then git:setup({ order = 1500 }) end
