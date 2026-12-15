import styled from 'styled-components';
import { FlexLayout } from '@labelu/components-react';

import { ReactComponent as Logo } from '@/assets/svg/LOGO.svg';

export const PRODUCT_NAME = 'hetu';
export const PRODUCT_ZH_NAME = '河图';

const BrandIcon = styled(Logo)`
  width: 32px;
  height: 32px;
  flex-shrink: 0;
`;

const BrandName = styled.span`
  font-size: 1.25rem;
  font-weight: 600;
  line-height: 1;
  color: #2951f2;
`;

const BrandZhName = styled.span`
  font-size: 0.875rem;
  line-height: 1;
  color: var(--color-text-secondary);
`;

const BrandLogo = () => {
  return (
    <FlexLayout flex items="center" gap=".5rem">
      <BrandIcon />
      <BrandName>{PRODUCT_NAME}</BrandName>
      <BrandZhName>{PRODUCT_ZH_NAME}</BrandZhName>
    </FlexLayout>
  );
};

export default BrandLogo;
