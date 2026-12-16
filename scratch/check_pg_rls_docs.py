# Let's check what PostgreSQL official documentation says about RESTRICTIVE policies when NO permissive policy exists

doc_quote = """
From PostgreSQL Official Documentation (v16) on CREATE POLICY:
"Policies can be either permissive, or restrictive. Permissive policies are combined with other permissive policies using the boolean OR operator, while restrictive policies are combined with other restrictive policies using the boolean AND operator. A query must pass at least one permissive policy (if any exist) and all restrictive policies in order to access a row.

Note that if any restrictive policies exist on a relation, at least one permissive policy must also exist, otherwise no records will be accessible."
"""
print(doc_quote)
