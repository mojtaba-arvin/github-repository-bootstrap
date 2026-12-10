class TemplateUpdateIdentityContractTests(unittest.TestCase):
    def test_apply_forwards_explicit_trusted_commit_identity(self):
        preview = self.ready_preview()
        identity = {"name": "Mojtaba Arvin", "email": "mojtaba@example.com"}
        applied = {
            "status": "PULL_REQUEST_CREATED",
            "pull_request_url": "https://github.com/example/consumer/pull/42",
            "pull_request_number": 42,
            "head_sha": "d" * 40,
            "verified_paths": ["bootstrap-manifest.json"],
        }
        with patch("template_update_contract.create_update_pr", return_value=applied) as engine:
            apply_template_update(
                preview,
                idempotency_key=idempotency_key_for_preview(preview),
                source_root=ROOT,
                github_api_client=self.client,
                gateway_child_result=self.gateway_child,
                commit_identity=identity,
            )
        self.assertEqual(engine.call_args.kwargs["commit_identity"], identity)

    def test_apply_rejects_invalid_commit_identity_before_writes(self):
        preview = self.ready_preview()
        invalid = {"name": "Mojtaba", "email": "not-an-email"}
        with patch("template_update_contract.create_update_pr") as engine:
            with self.assertRaisesRegex(ValueError, "trusted commit identity"):
                apply_template_update(
                    preview,
                    idempotency_key=idempotency_key_for_preview(preview),
                    source_root=ROOT,
                    github_api_client=self.client,
                    gateway_child_result=self.gateway_child,
                    commit_identity=invalid,
                )
        engine.assert_not_called()

