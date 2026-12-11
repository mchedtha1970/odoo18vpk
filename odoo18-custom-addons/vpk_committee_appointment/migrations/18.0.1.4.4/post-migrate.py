def migrate(cr, version):
    cr.execute(
        """
        WITH ranked AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY COALESCE(request_id, 0), COALESCE(requisition_id, 0), committee_type
                       ORDER BY id
                   ) * 10 AS new_seq
            FROM procurement_committee
        )
        UPDATE procurement_committee pc
        SET sequence = ranked.new_seq
        FROM ranked
        WHERE pc.id = ranked.id
        """
    )