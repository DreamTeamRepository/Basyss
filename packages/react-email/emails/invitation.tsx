import { Text } from "@react-email/components"
import { LinkButton } from "../ui/Button"
import { Heading } from "../ui/Heading"
import { Layout } from "../ui/Layout"
import { Link } from "../ui/Link"

type InvitationProps = {
  project_name: string
  organization_name: string
  role: string
  email: string
  link: string
  valid_days: string
}

export default function Invitation({
  project_name = "{{ project_name }}",
  organization_name = "{{ organization_name }}",
  role = "{{ role }}",
  email = "{{ email }}",
  link = "{{ link }}",
  valid_days = "{{ valid_days }}",
}: InvitationProps) {
  return (
    <Layout
      title={`${project_name} - Invitación`}
      preview={`Te invitaron a ${organization_name}`}
      project_name={project_name}
    >
      <Heading>Te invitaron a {organization_name}</Heading>
      <Text style={bodyTextStyle}>
        Te sumaron como {role} de {organization_name} en {project_name}.
        Aceptá la invitación con el botón:
      </Text>
      <LinkButton href={link}>Aceptar invitación</LinkButton>
      <Text style={supportingTextStyle}>
        O copiá este link en el navegador:
        <br />
        <Link href={link}>{link}</Link>
      </Text>
      <Text style={supportingTextStyle}>
        La invitación es para {email} y vence en {valid_days} días.
      </Text>
      <Text style={supportingTextStyle}>
        Si no esperabas este email, podés ignorarlo.
      </Text>
    </Layout>
  )
}

const bodyTextStyle = {
  color: "#334155",
  fontSize: "15px",
  lineHeight: "26px",
  margin: "0 0 18px",
}

const supportingTextStyle = {
  color: "#64748b",
  fontSize: "14px",
  lineHeight: "23px",
  margin: "0 0 16px",
}
