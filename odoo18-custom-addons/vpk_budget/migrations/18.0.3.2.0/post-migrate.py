def migrate(cr, version):
    cr.execute(
        """
        UPDATE mail_activity a
           SET vpk_budget_notify_rule_id = d.res_id
          FROM ir_model_data d
         WHERE d.module = 'vpk_budget'
           AND d.name = 'notify_rule_submitted'
           AND a.res_model = 'departmental.budget.request'
           AND a.vpk_budget_notify_rule_id IS NULL
           AND a.summary LIKE 'รับคำของบ %%'
        """
    )
