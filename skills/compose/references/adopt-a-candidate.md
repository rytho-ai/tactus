# Adopt a candidate

1. **Record the base.** Read `git status --short`, `git log -1` and the existing candidate's
   receipt. Locate the musical choice in source before editing. For a parallel structural
   experiment, use a branch/worktree; ordinary small edits can remain in the checkout.
2. **Render a separate candidate.** Use a new `--out` and inspect its receipt's `git`,
   `source_files`, `dependency_lock`, `parameters` and material refs. An uncommitted
   candidate can have `dirty: true` and a patch; its HEAD alone is not the candidate.
   Keep listener-facing outputs in the main checkout's ignored `runs/` or another durable
   location, including when rendering from a disposable worktree.
3. **Adopt the listener's choice in source.** Set the selected defaults or material refs.
   If this changes what ran, render again and compare every output hash before identifying
   it as the selected result. Use [Saved takes](../../references/runtime.md#saved-takes) when
   a performance varies between runs. To find out whether it does, render the same source
   and parameters twice and compare each output's `sha256` in the two manifests. Builtin DSP,
   synthesis, devices and fluidsynth rendered identically in every work measured; a VST
   instrument with free-running oscillators (OB-Xf in one work) did not, and parts that follow
   it (a level fitted to the sum) differ slightly too. Measurements alone do not establish
   musical approval.
   After adopting, free the candidates that were not chosen: `tactus prune RUN_DIR...` removes
   their original arrays (often over a gigabyte per run) and keeps their audio and receipts.
   Keep the arrays of the adopted run and of any run you may continue from.
4. **Preserve audio and commit the revision.** Follow
   [Keeping a candidate](../../references/runtime.md#keeping-a-candidate) to pin the approved
   audio and name its run/hash in the commit message. Review/stage only the intended source,
   refs and lock changes. Git preserves refs, not the referenced audio: retain the pool and
   listener-facing files, and arrange a separate backup when sharing or moving machines.
5. **Verify the connection.** Check `git show --stat HEAD` and source/lock hashes against
   the chosen receipt. That receipt retains its original pre-commit attribution; never edit
   it to claim the new HEAD. A new render from the committed source provides a clean receipt
   linked to that commit. Compare all output hashes if claiming exact reproduction; otherwise
   report which audio was approved and which later render has not been verified/listened to.

Completion: the revision commit explains the musical change and identifies the preserved
approved audio; source and receipt identities are accounted for. Report the commit and run
to the user. Committing the Tactus product itself is a separate maintenance action.
