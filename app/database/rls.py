"""
Ledgerline: RLS

Upgrade:
- Holds SQL commands required to enable and enforce RLS in our DB

Downgrade:
- Holds SQL Commands required to disable RLS in our DB

"""


def RLS_upgrade(table: str, policy_name: str):
    return f"""
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {table} FORCE ROW LEVEL SECURITY;  -- for app_user that creates tables

        CREATE POLICY {policy_name} ON {table}

            FOR ALL  -- all operations (USING + WITH CHECK)

        USING (platform_id = current_setting('app.platform_id', true))  -- for reads
        WITH CHECK (platform_id = current_setting('app.platform_id', true))  -- for writes
"""


def RLS_downgrade(table: str, policy_name: str):
    return f"""
        DROP POLICY {policy_name} ON {table};

        ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;  -- for app_user that creates tables
        ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
"""




# safe to use f-strings: bc values are hardcoded and not user input

TO_CHANGE = [{
    'table': 'accounts',
    'policy_name': 'accounts_rls'
},{
    'table': 'transactions',
    'policy_name': 'transactions_rls'
},{
    'table': 'ledger_entries',
    'policy_name': 'ledger_entries_rls'
}]


# NOTE: do not add rls to api_keys table ! 
# it will expect id for RLS (by that point, we haven't grabbed ID to be used in RLS)