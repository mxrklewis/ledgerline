
# to be used by database module
output "backend_sg" {
  value = aws_security_group.backend.id
}